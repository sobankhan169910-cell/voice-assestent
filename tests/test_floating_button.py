import unittest
from unittest.mock import Mock, patch

from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication

from src.gui import FloatingMicrophoneButton, UrduVoiceTypingWindow
from src.text_insertion import TextTypingError


class FloatingMicrophoneButtonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_is_topmost_and_does_not_take_focus(self) -> None:
        button = FloatingMicrophoneButton()
        flags = button.windowFlags()

        self.assertTrue(flags & Qt.WindowType.WindowStaysOnTopHint)
        self.assertTrue(flags & Qt.WindowType.WindowDoesNotAcceptFocus)
        self.assertTrue(button.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating))
        button.close()

    def test_click_and_drag_are_distinguished(self) -> None:
        button = FloatingMicrophoneButton()
        button.move(100, 100)
        clicks = []
        button.clicked.connect(lambda: clicks.append(True))

        self._mouse_event(
            button,
            QEvent.Type.MouseButtonPress,
            QPointF(5, 5),
            QPointF(105, 105),
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.LeftButton,
        )
        self._mouse_event(
            button,
            QEvent.Type.MouseButtonRelease,
            QPointF(5, 5),
            QPointF(105, 105),
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.NoButton,
        )
        self.assertEqual(clicks, [True])

        self._mouse_event(
            button,
            QEvent.Type.MouseButtonPress,
            QPointF(5, 5),
            QPointF(105, 105),
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.LeftButton,
        )
        self._mouse_event(
            button,
            QEvent.Type.MouseMove,
            QPointF(45, 5),
            QPointF(145, 105),
            Qt.MouseButton.NoButton,
            Qt.MouseButton.LeftButton,
        )
        self._mouse_event(
            button,
            QEvent.Type.MouseButtonRelease,
            QPointF(45, 5),
            QPointF(145, 105),
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.NoButton,
        )

        self.assertEqual(clicks, [True])
        self.assertEqual(button.pos().x(), 140)
        button.close()

    def test_transcription_is_typed_and_kept_in_the_editor(self) -> None:
        window = UrduVoiceTypingWindow()
        window.text_typer = Mock()
        window.text_box.setPlainText("پہلا جملہ۔")
        window.floating_button.set_busy(True)
        window.results.put(("text", "دوسرا جملہ۔"))

        window._process_results()

        window.text_typer.type_text.assert_called_once_with("دوسرا جملہ۔")
        self.assertEqual(
            window.text_box.toPlainText(),
            "پہلا جملہ۔\nدوسرا جملہ۔",
        )
        self.assertTrue(window.floating_button.isEnabled())
        self.assertTrue(window.start_button.isEnabled())
        window.close()

    @patch("src.gui.QMessageBox.warning")
    def test_keeps_transcription_when_windows_rejects_typing(self, show_warning) -> None:
        window = UrduVoiceTypingWindow()
        window.text_typer = Mock()
        window.text_typer.type_text.side_effect = TextTypingError("Input rejected.")
        window.results.put(("text", "اردو عبارت۔"))

        window._process_results()

        self.assertEqual(window.text_box.toPlainText(), "اردو عبارت۔")
        self.assertEqual(window.status_label.text(), "Ready to record")
        show_warning.assert_called_once()
        window.close()

    @staticmethod
    def _mouse_event(
        button,
        event_type,
        local_position,
        global_position,
        button_value,
        buttons,
    ) -> None:
        event = QMouseEvent(
            event_type,
            local_position,
            local_position,
            global_position,
            button_value,
            buttons,
            Qt.KeyboardModifier.NoModifier,
        )
        if event_type == QEvent.Type.MouseButtonPress:
            button.mousePressEvent(event)
        elif event_type == QEvent.Type.MouseButtonRelease:
            button.mouseReleaseEvent(event)
        else:
            button.mouseMoveEvent(event)


if __name__ == "__main__":
    unittest.main()
