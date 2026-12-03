import json
import time
import uuid
from pathlib import Path

from kivy.app import App
from kivy.clock import Clock
from kivy.metrics import dp, sp
from kivy.utils import get_color_from_hex, platform
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.textinput import TextInput


ANDROID = platform == "android"
ANDROID_PACKAGE = "org.urduvoice.typing"

if ANDROID:
    from android.permissions import check_permission, request_permissions
    from jnius import autoclass


class UrduVoiceTypingApp(App):
    def build(self):
        self.title = "اردو وائس ٹائپنگ"
        self._data_directory = Path(self.user_data_dir)
        self._command_directory = self._data_directory / "overlay_commands"
        self._command_directory.mkdir(parents=True, exist_ok=True)
        self._state_path = self._data_directory / "overlay_state.json"
        self._syncing_text = False
        self._last_service_text = ""
        self._pending_text_event = None
        self._state = {}

        root = BoxLayout(
            orientation="vertical",
            padding=dp(20),
            spacing=dp(14),
        )
        root.canvas.before.clear()
        with root.canvas.before:
            from kivy.graphics import Color, Rectangle

            Color(*get_color_from_hex("#101821"))
            self._background = Rectangle(pos=root.pos, size=root.size)
        root.bind(
            pos=lambda widget, value: setattr(self._background, "pos", value),
            size=lambda widget, value: setattr(self._background, "size", value),
        )

        heading = Label(
            text="اردو وائس ٹائپنگ",
            color=get_color_from_hex("#F3F5F8"),
            font_size=sp(25),
            size_hint_y=None,
            height=dp(52),
            halign="right",
            text_size=(None, None),
            font_direction="rtl",
        )
        root.add_widget(heading)

        self.status_label = Label(
            text="مائیک بٹن دبائیں اور اردو میں بولیں۔",
            color=get_color_from_hex("#AEBBC7"),
            font_size=sp(15),
            size_hint_y=None,
            height=dp(52),
            halign="center",
            font_direction="rtl",
        )
        root.add_widget(self.status_label)

        self.mic_button = Button(
            text="Mic On\n🎙",
            font_size=sp(23),
            bold=True,
            color=get_color_from_hex("#10211F"),
            background_normal="",
            background_color=get_color_from_hex("#71CBBE"),
            size_hint=(None, None),
            size=(dp(160), dp(160)),
            pos_hint={"center_x": 0.5},
        )
        self.mic_button.bind(on_press=self._on_mic_pressed)
        root.add_widget(self.mic_button)

        self.transcript = TextInput(
            text="",
            hint_text="آپ کی اردو تحریر یہاں ظاہر ہوگی",
            multiline=True,
            font_size=sp(21),
            foreground_color=get_color_from_hex("#F3F5F8"),
            hint_text_color=get_color_from_hex("#71818E"),
            background_normal="",
            background_active="",
            background_color=get_color_from_hex("#19242F"),
            cursor_color=get_color_from_hex("#79CFC1"),
            padding=(dp(14), dp(14)),
            halign="right",
            base_direction="rtl",
        )
        self.transcript.bind(text=self._on_text_changed)
        root.add_widget(self.transcript)

        controls = BoxLayout(
            size_hint_y=None,
            height=dp(52),
            spacing=dp(10),
        )
        self.overlay_button = Button(
            text="فلوٹنگ مائیک آن کریں",
            font_size=sp(14),
            background_normal="",
            background_color=get_color_from_hex("#243543"),
        )
        self.overlay_button.bind(on_press=self._on_overlay_pressed)
        clear_button = Button(
            text="متن صاف کریں",
            font_size=sp(14),
            background_normal="",
            background_color=get_color_from_hex("#243543"),
        )
        clear_button.bind(on_press=self._clear_transcript)
        controls.add_widget(self.overlay_button)
        controls.add_widget(clear_button)
        root.add_widget(controls)

        if not ANDROID:
            self.status_label.text = (
                "یہ الگ companion app Android پر Buildozer کے ذریعے چلتی ہے۔"
            )
            self.mic_button.disabled = True
            self.overlay_button.disabled = True
        else:
            Clock.schedule_interval(self._refresh_service_state, 0.4)

        return root

    def _on_mic_pressed(self, _button):
        if not ANDROID:
            return
        if self._state.get("active"):
            self._write_command("toggle")
        else:
            self._ensure_service("start")

    def _on_overlay_pressed(self, _button):
        if not ANDROID:
            return
        if self._state.get("active"):
            self._write_command("stop_service")
            return
        self._ensure_service()

    def _ensure_service(self, initial_action=None):
        try:
            activity = autoclass("org.kivy.android.PythonActivity").mActivity
            settings = autoclass("android.provider.Settings")
            if not settings.canDrawOverlays(activity):
                intent = autoclass("android.content.Intent")(
                    settings.ACTION_MANAGE_OVERLAY_PERMISSION
                )
                package_uri = autoclass("android.net.Uri").parse(
                    "package:" + activity.getPackageName()
                )
                intent.setData(package_uri)
                activity.startActivity(intent)
                self._set_status("Settings میں 'Display over other apps' اجازت دیں۔")
                return

            permissions = ["android.permission.RECORD_AUDIO"]
            build = autoclass("android.os.Build")
            if build.VERSION.SDK_INT >= 33:
                permissions.append("android.permission.POST_NOTIFICATIONS")

            if any(not check_permission(permission) for permission in permissions):
                request_permissions(
                    permissions,
                    lambda _permissions, grants: self._on_permissions_granted(
                        grants, initial_action
                    ),
                )
                return

            self._start_overlay_service(initial_action)
        except Exception as error:
            self._set_status(f"Android اجازت چیک نہیں ہو سکی: {error}", error=True)

    def _on_permissions_granted(self, grants, initial_action):
        if not grants or not all(grants):
            self._set_status(
                "مائیک اور notification اجازتیں ضروری ہیں۔ Settings سے اجازت دیں۔",
                error=True,
            )
            return
        self._start_overlay_service(initial_action)

    def _start_overlay_service(self, initial_action=None):
        try:
            service_class = autoclass(f"{ANDROID_PACKAGE}.ServiceOverlay")
            activity = autoclass("org.kivy.android.PythonActivity").mActivity
            service_class.start(activity, str(self._data_directory))
            if initial_action:
                self._write_command(initial_action)
            self._set_status("فلوٹنگ مائیک فعال ہے؛ notification سے اسے بند کریں۔")
        except Exception as error:
            self._set_status(f"Android service شروع نہیں ہوئی: {error}", error=True)

    def _write_command(self, action, **payload):
        try:
            command = {"action": action, **payload}
            destination = self._command_directory / f"{uuid.uuid4().hex}.json"
            temporary = destination.with_suffix(".tmp")
            temporary.write_text(
                json.dumps(command, ensure_ascii=False),
                encoding="utf-8",
            )
            temporary.replace(destination)
        except OSError as error:
            self._set_status(f"Service command محفوظ نہیں ہوئی: {error}", error=True)

    def _refresh_service_state(self, _elapsed):
        if not ANDROID or not self._state_path.exists():
            return
        try:
            state = json.loads(self._state_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            self._set_status(f"Service state نہیں پڑھی جا سکی: {error}", error=True)
            return
        if not isinstance(state, dict):
            self._set_status("Service state کی ساخت درست نہیں۔", error=True)
            return

        self._state = state
        heartbeat = state.get("heartbeat")
        if state.get("active") and (
            not isinstance(heartbeat, (int, float))
            or time.time() - heartbeat > 6
        ):
            self._state["active"] = False
            self._state["listening"] = False
            self._state["status"] = "Floating mic service بند ہو گئی۔ دوبارہ فعال کریں۔"
            self._state["error"] = True
            state = self._state
        transcript = state.get("text", "")
        if transcript != self._last_service_text:
            self._last_service_text = transcript
            self._syncing_text = True
            self.transcript.text = transcript
            self._syncing_text = False

        is_listening = state.get("listening", False)
        self.mic_button.text = "Mic Off\n■" if is_listening else "Mic On\n🎙"
        self.mic_button.background_color = get_color_from_hex(
            "#D66B72" if is_listening else "#71CBBE"
        )
        self.overlay_button.text = (
            "فلوٹنگ مائیک بند کریں"
            if state.get("active")
            else "فلوٹنگ مائیک آن کریں"
        )
        self._set_status(state.get("status", "تیار ہے۔"), state.get("error", False))

    def _on_text_changed(self, _widget, text):
        if not ANDROID or self._syncing_text or not self._state.get("active"):
            return
        if self._pending_text_event is not None:
            self._pending_text_event.cancel()
        self._pending_text_event = Clock.schedule_once(
            lambda _elapsed: self._write_command("set_text", text=text),
            0.35,
        )

    def _clear_transcript(self, _button):
        self.transcript.text = ""
        self._last_service_text = ""
        if ANDROID and self._state.get("active"):
            self._write_command("clear")
        self._set_status("متن صاف کر دیا گیا۔")

    def _set_status(self, message, error=False):
        self.status_label.text = message
        self.status_label.color = get_color_from_hex(
            "#FF9A9F" if error else "#AEBBC7"
        )


if __name__ == "__main__":
    UrduVoiceTypingApp().run()
