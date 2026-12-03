import json
import os
import sys
import time
from pathlib import Path

from jnius import PythonJavaClass, autoclass, java_method

from urdu_text import format_urdu_transcript


class _Runnable(PythonJavaClass):
    __javainterfaces__ = ["java/lang/Runnable"]
    __javacontext__ = "app"

    def __init__(self, owner, callback):
        super().__init__()
        self.owner = owner
        self.callback = callback

    @java_method("()V")
    def run(self):
        try:
            self.callback()
        finally:
            self.owner._runnables.discard(self)


class _OverlayClickListener(PythonJavaClass):
    __javainterfaces__ = ["android/view/View$OnClickListener"]
    __javacontext__ = "app"

    def __init__(self, controller):
        super().__init__()
        self.controller = controller

    @java_method("(Landroid/view/View;)V")
    def onClick(self, _view):
        self.controller.toggle_listening()


class _SpeechListener(PythonJavaClass):
    __javainterfaces__ = ["android/speech/RecognitionListener"]
    __javacontext__ = "app"

    def __init__(self, controller):
        super().__init__()
        self.controller = controller

    @java_method("(Landroid/os/Bundle;)V")
    def onReadyForSpeech(self, _params):
        self.controller._set_state(listening=True, status="سن رہے ہیں… اردو میں بولیں۔")

    @java_method("()V")
    def onBeginningOfSpeech(self):
        return

    @java_method("(F)V")
    def onRmsChanged(self, _rms):
        return

    @java_method("([B)V")
    def onBufferReceived(self, _buffer):
        return

    @java_method("()V")
    def onEndOfSpeech(self):
        self.controller._set_state(status="آواز سے متن تیار ہو رہا ہے…")

    @java_method("(I)V")
    def onError(self, error_code):
        self.controller._on_recognition_error(error_code)

    @java_method("(Landroid/os/Bundle;)V")
    def onResults(self, results):
        self.controller._on_recognition_results(results)

    @java_method("(Landroid/os/Bundle;)V")
    def onPartialResults(self, _results):
        return

    @java_method("(ILandroid/os/Bundle;)V")
    def onEvent(self, _event_type, _params):
        return


class OverlayService:
    def __init__(self, context, storage_directory):
        self.context = context
        self.storage_directory = Path(storage_directory)
        self.command_directory = self.storage_directory / "overlay_commands"
        self.state_path = self.storage_directory / "overlay_state.json"
        self.handler = autoclass("android.os.Handler")(
            autoclass("android.os.Looper").getMainLooper()
        )
        self._runnables = set()
        self._listening = False
        self._stopping = False
        self._recognizer = None
        self._listener = _SpeechListener(self)
        self._last_heartbeat = 0.0
        self._overlay = None
        self._window_manager = None
        self._overlay_click_listener = None
        self._state = {
            "active": True,
            "listening": False,
            "text": "",
            "status": "فلوٹنگ مائیک تیار ہے۔",
            "error": False,
            "heartbeat": time.time(),
        }

    def start(self):
        self.storage_directory.mkdir(parents=True, exist_ok=True)
        self.command_directory.mkdir(parents=True, exist_ok=True)
        if self.state_path.exists():
            try:
                saved_state = json.loads(
                    self.state_path.read_text(encoding="utf-8")
                )
                if isinstance(saved_state, dict):
                    self._state["text"] = str(saved_state.get("text", ""))
            except (OSError, json.JSONDecodeError) as error:
                self._state["status"] = f"پچھلا متن نہیں پڑھا جا سکا: {error}"
                self._state["error"] = True
        self._write_state()
        self._last_heartbeat = time.time()
        self._run_on_main(self._add_overlay)

    def run(self):
        while not self._stopping:
            self._process_commands()
            now = time.time()
            if now - self._last_heartbeat >= 2:
                try:
                    self._write_state(heartbeat=now)
                    self._last_heartbeat = now
                except OSError as error:
                    print(f"Could not update service heartbeat: {error}", file=sys.stderr)
            time.sleep(0.5)

    def _run_on_main(self, callback):
        runnable = _Runnable(self, callback)
        self._runnables.add(runnable)
        self.handler.post(runnable)

    def _process_commands(self):
        try:
            command_files = sorted(self.command_directory.glob("*.json"))
        except OSError as error:
            self._set_state(status=f"کمانڈ نہیں پڑھی جا سکی: {error}", error=True)
            return

        for command_file in command_files:
            try:
                command = json.loads(command_file.read_text(encoding="utf-8"))
                command_file.unlink()
            except (OSError, json.JSONDecodeError) as error:
                self._set_state(status=f"کمانڈ فائل درست نہیں: {error}", error=True)
                if isinstance(error, json.JSONDecodeError):
                    try:
                        command_file.unlink(missing_ok=True)
                    except OSError as cleanup_error:
                        self._set_state(
                            status=f"خراب کمانڈ فائل صاف نہیں ہوئی: {cleanup_error}",
                            error=True,
                        )
                continue

            if not isinstance(command, dict):
                self._set_state(status="کمانڈ کی ساخت درست نہیں۔", error=True)
                continue

            action = command.get("action")
            if action == "start":
                self._run_on_main(self.start_listening)
            elif action == "stop":
                self._run_on_main(self.stop_listening)
            elif action == "toggle":
                self._run_on_main(self.toggle_listening)
            elif action == "clear":
                try:
                    self._state["text"] = ""
                    self._write_state(status="متن صاف کر دیا گیا۔")
                except OSError as error:
                    self._set_state(status=f"متن صاف نہیں ہو سکا: {error}", error=True)
            elif action == "set_text":
                try:
                    self._state["text"] = str(command.get("text", ""))
                    self._write_state()
                except OSError as error:
                    self._set_state(status=f"متن محفوظ نہیں ہو سکا: {error}", error=True)
            elif action == "stop_service":
                self._stopping = True
                break
            else:
                self._set_state(status="نامعلوم service command موصول ہوئی۔", error=True)

    def _add_overlay(self):
        settings = autoclass("android.provider.Settings")
        if not settings.canDrawOverlays(self.context):
            self._set_state(
                status="Overlay اجازت بند ہے۔ ایپ کھول کر اجازت دوبارہ دیں。",
                error=True,
            )
            return

        try:
            TextView = autoclass("android.widget.TextView")
            Color = autoclass("android.graphics.Color")
            GradientDrawable = autoclass("android.graphics.drawable.GradientDrawable")
            LayoutParams = autoclass("android.view.WindowManager$LayoutParams")
            Gravity = autoclass("android.view.Gravity")
            Context = autoclass("android.content.Context")
            PixelFormat = autoclass("android.graphics.PixelFormat")

            density = self.context.getResources().getDisplayMetrics().density
            button = TextView(self.context)
            button.setText("🎙")
            button.setTextSize(26)
            button.setTextColor(Color.WHITE)
            button.setGravity(Gravity.CENTER)
            button.setContentDescription("Urdu microphone toggle")
            background = GradientDrawable()
            background.setShape(GradientDrawable.OVAL)
            background.setColor(Color.parseColor("#71CBBE"))
            button.setBackground(background)
            button.setElevation(8 * density)
            self._overlay_click_listener = _OverlayClickListener(self)
            button.setOnClickListener(self._overlay_click_listener)

            width = int(64 * density)
            flags = (
                LayoutParams.FLAG_NOT_FOCUSABLE
                | LayoutParams.FLAG_NOT_TOUCH_MODAL
                | LayoutParams.FLAG_LAYOUT_IN_SCREEN
            )
            params = LayoutParams(
                width,
                width,
                LayoutParams.TYPE_APPLICATION_OVERLAY,
                flags,
                PixelFormat.TRANSLUCENT,
            )
            params.gravity = Gravity.TOP | Gravity.RIGHT
            params.x = int(14 * density)
            params.y = int(180 * density)
            self._window_manager = self.context.getSystemService(
                Context.WINDOW_SERVICE
            )
            self._window_manager.addView(button, params)
            self._overlay = button
            self._write_state(status="فلوٹنگ مائیک فعال ہے۔")
        except Exception as error:
            self._set_state(status=f"Overlay ظاہر نہیں ہو سکا: {error}", error=True)

    def toggle_listening(self):
        if self._listening:
            self.stop_listening()
        else:
            self.start_listening()

    def start_listening(self):
        if self._listening:
            return
        try:
            SpeechRecognizer = autoclass("android.speech.SpeechRecognizer")
            RecognizerIntent = autoclass("android.speech.RecognizerIntent")
            Intent = autoclass("android.content.Intent")
            if not SpeechRecognizer.isRecognitionAvailable(self.context):
                raise RuntimeError("اس آلے پر speech recognition دستیاب نہیں۔")

            if self._recognizer is None:
                self._recognizer = SpeechRecognizer.createSpeechRecognizer(
                    self.context
                )
                self._recognizer.setRecognitionListener(self._listener)

            intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
            intent.putExtra(
                RecognizerIntent.EXTRA_LANGUAGE_MODEL,
                RecognizerIntent.LANGUAGE_MODEL_FREE_FORM,
            )
            intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE, "ur-PK")
            intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE_PREFERENCE, "ur-PK")
            intent.putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, True)
            self._recognizer.startListening(intent)
            self._listening = True
            self._set_state(listening=True, status="سن رہے ہیں… اردو میں بولیں۔")
            self._refresh_overlay()
        except Exception as error:
            self._listening = False
            self._set_state(status=f"Speech recognition شروع نہیں ہوئی: {error}", error=True)
            self._refresh_overlay()

    def stop_listening(self):
        if not self._listening:
            return
        message = "مائیکروفون بند ہے۔"
        failed = False
        try:
            if self._recognizer is not None:
                self._recognizer.stopListening()
        except Exception as error:
            message = f"Listening بند نہیں ہوئی: {error}"
            failed = True
        self._listening = False
        self._set_state(status=message, error=failed)
        self._refresh_overlay()

    def _on_recognition_results(self, results):
        self._listening = False
        try:
            recognizer = autoclass("android.speech.SpeechRecognizer")
            candidates = results.getStringArrayList(
                recognizer.RESULTS_RECOGNITION
            )
            if candidates is None or candidates.size() == 0:
                raise ValueError("تقریر سے متن نہیں ملا۔")
            recognized = format_urdu_transcript(str(candidates.get(0)))
            current = self._state.get("text", "").strip()
            self._state["text"] = f"{current} {recognized}".strip()
            self._write_state(
                status="اردو متن تیار ہے۔ اسے تبدیل یا نقل کر سکتے ہیں۔",
                error=False,
            )
        except (OSError, ValueError, TypeError) as error:
            self._set_state(status=str(error), error=True)
        finally:
            self._refresh_overlay()

    def _on_recognition_error(self, error_code):
        self._listening = False
        errors = {
            1: "Speech recognition کا جواب دیر سے آیا۔ دوبارہ کوشش کریں۔",
            2: "Recognition سروس تک رسائی نہیں ہو سکی۔",
            3: "مائیکروفون سے آڈیو نہیں ملا۔",
            5: "کوئی آواز نہیں ملی۔ دوبارہ کوشش کریں۔",
            6: "آواز نہیں ملی۔",
            7: "تقریر واضح طور پر نہیں پہچانی گئی۔",
            8: "Recognition سروس مصروف ہے۔",
            9: "مائیکروفون کی اجازت نہیں ہے۔",
            12: "اس سروس میں Urdu زبان دستیاب نہیں۔",
            13: "Urdu recognition ماڈل دستیاب نہیں۔",
        }
        self._set_state(
            status=errors.get(
                int(error_code),
                f"Speech recognition error {error_code}.",
            ),
            error=True,
        )
        self._refresh_overlay()

    def _set_state(self, **changes):
        self._state.update(changes)
        try:
            self._write_state()
        except OSError as error:
            print(f"Could not write voice app state: {error}", file=sys.stderr)

    def _write_state(self, **changes):
        self._state.update(changes)
        temporary_path = self.state_path.with_suffix(".tmp")
        temporary_path.write_text(
            json.dumps(self._state, ensure_ascii=False),
            encoding="utf-8",
        )
        temporary_path.replace(self.state_path)

    def _refresh_overlay(self):
        if self._overlay is None:
            return
        try:
            Color = autoclass("android.graphics.Color")
            GradientDrawable = autoclass("android.graphics.drawable.GradientDrawable")
            self._overlay.setText("■" if self._listening else "🎙")
            self._overlay.setContentDescription(
                "Stop Urdu recognition" if self._listening else "Start Urdu recognition"
            )
            background = GradientDrawable()
            background.setShape(GradientDrawable.OVAL)
            background.setColor(
                Color.parseColor("#D66B72" if self._listening else "#71CBBE")
            )
            self._overlay.setBackground(background)
        except Exception as error:
            self._set_state(status=f"Floating button update failed: {error}", error=True)

    def _shutdown_on_main(self):
        self.stop_listening()
        if self._recognizer is not None:
            self._recognizer.destroy()
            self._recognizer = None
        if self._overlay is not None and self._window_manager is not None:
            try:
                self._window_manager.removeView(self._overlay)
            except Exception as error:
                print(f"Could not remove floating button: {error}", file=sys.stderr)
            self._overlay = None
        self._set_state(active=False, listening=False, status="فلوٹنگ مائیک بند ہے۔")
        self.context.stopSelf()


def main():
    argument = os.environ.get("PYTHON_SERVICE_ARGUMENT", "")
    storage_directory = argument.strip()
    if not storage_directory:
        raise RuntimeError("Overlay service storage path was not supplied.")

    python_service = autoclass("org.kivy.android.PythonService")
    service = python_service.mService
    controller = OverlayService(service, storage_directory)
    try:
        controller.start()
        controller.run()
    finally:
        controller._run_on_main(controller._shutdown_on_main)


if __name__ == "__main__":
    main()
