from queue import Empty, Queue
from threading import Thread

from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from src.speech_recognition import MicrophoneError, UrduSpeechRecognizer
from src.text_insertion import TextTypingError, WindowsTextTyper


class FloatingMicrophoneButton(QPushButton):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.Tool
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setFixedSize(72, 72)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setAccessibleName("Urdu voice typing microphone")
        self.setToolTip("Click to start or stop recording Urdu. Drag to move.")
        self.setStyleSheet(
            """
            QPushButton {
                background-color: #3867d6; border: 2px solid #6f94ed;
                border-radius: 36px; color: white; font-size: 30px;
            }
            QPushButton:hover { background-color: #4778e8; }
            QPushButton[recording="true"] { background-color: #ad3f49; border-color: #ed7880; }
            QPushButton[busy="true"] { background-color: #7a6133; border-color: #d3ae62; }
            """
        )
        self.setText("🎙")
        self._press_position: QPoint | None = None
        self._window_position: QPoint | None = None
        self._dragging = False

    def set_recording(self, recording: bool) -> None:
        self.setProperty("recording", recording)
        self.setProperty("busy", False)
        self.setText("■" if recording else "🎙")
        self.setEnabled(True)
        self.setToolTip(
            "Recording… Click to stop."
            if recording
            else "Click to start or stop recording Urdu. Drag to move."
        )
        self.style().unpolish(self)
        self.style().polish(self)

    def set_busy(self, busy: bool) -> None:
        self.setProperty("recording", False)
        self.setProperty("busy", busy)
        self.setText("…" if busy else "🎙")
        self.setEnabled(not busy)
        self.setToolTip("Transcribing…" if busy else "Click to record Urdu. Drag to move.")
        self.style().unpolish(self)
        self.style().polish(self)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_position = event.globalPosition().toPoint()
            self._window_position = self.pos()
            self._dragging = False
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if (
            self._press_position is not None
            and self._window_position is not None
            and event.buttons() & Qt.MouseButton.LeftButton
        ):
            current_position = event.globalPosition().toPoint()
            distance = (current_position - self._press_position).manhattanLength()
            if self._dragging or distance >= QApplication.startDragDistance():
                self._dragging = True
                self.move(self._window_position + current_position - self._press_position)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._press_position is not None:
            was_dragging = self._dragging
            self._press_position = None
            self._window_position = None
            self._dragging = False
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            if not was_dragging:
                self.clicked.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)


class UrduVoiceTypingWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Urdu Voice Typing")
        self.setMinimumSize(680, 520)
        self.setStyleSheet(
            """
            QMainWindow, QWidget { background-color: #17191f; color: #f2f3f5; }
            QLabel#title { font-size: 24px; font-weight: 600; }
            QLabel#status { color: #aeb4c0; font-size: 14px; }
            QTextEdit {
                background-color: #222630; border: 1px solid #383e4b;
                border-radius: 10px; padding: 14px; color: #f2f3f5;
                selection-background-color: #3867d6;
            }
            QPushButton {
                background-color: #303642; border: none; border-radius: 8px;
                padding: 11px 18px; min-height: 28px;
                color: #f2f3f5; font-size: 14px;
            }
            QPushButton:hover { background-color: #414958; }
            QPushButton:disabled { color: #777e8a; background-color: #252a33; }
            QPushButton#record { background-color: #3867d6; font-weight: 600; }
            QPushButton#record:hover { background-color: #4778e8; }
            QPushButton#stop { background-color: #ad3f49; font-weight: 600; }
            QPushButton#stop:hover { background-color: #c24d58; }
            """
        )

        self.recognizer = UrduSpeechRecognizer()
        self.text_typer = WindowsTextTyper()
        self.results: Queue[tuple[str, str]] = Queue()
        self.recording = False

        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(16)

        title = QLabel("Urdu Voice Typing")
        title.setObjectName("title")
        layout.addWidget(title)

        self.status_label = QLabel("Ready to record")
        self.status_label.setObjectName("status")
        layout.addWidget(self.status_label)

        self.text_box = QTextEdit()
        self.text_box.setPlaceholderText("Your Urdu transcription will appear here…")
        self.text_box.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.text_box.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.text_box.setFont(self._urdu_font())
        layout.addWidget(self.text_box, stretch=1)

        controls = QHBoxLayout()
        self.start_button = QPushButton("Start Recording")
        self.start_button.setObjectName("record")
        self.start_button.clicked.connect(self.start_recording)
        controls.addWidget(self.start_button)

        self.stop_button = QPushButton("Stop Recording")
        self.stop_button.setObjectName("stop")
        self.stop_button.setEnabled(False)
        self.stop_button.clicked.connect(self.stop_recording)
        controls.addWidget(self.stop_button)

        self.copy_button = QPushButton("Copy Text")
        self.copy_button.clicked.connect(self.copy_text)
        controls.addWidget(self.copy_button)

        self.clear_button = QPushButton("Clear Text")
        self.clear_button.clicked.connect(self.text_box.clear)
        controls.addWidget(self.clear_button)
        layout.addLayout(controls)

        self.setCentralWidget(container)
        self.floating_button = FloatingMicrophoneButton()
        self.floating_button.clicked.connect(self.toggle_recording)
        screen = QApplication.primaryScreen()
        if screen is not None:
            bounds = screen.availableGeometry()
            self.floating_button.move(
                bounds.right() - self.floating_button.width() - 24,
                bounds.top() + 96,
            )
        else:
            self.floating_button.move(100, 100)

        self.result_timer = QTimer(self)
        self.result_timer.timeout.connect(self._process_results)
        self.result_timer.start(100)

    @staticmethod
    def _urdu_font() -> QFont:
        available_fonts = set(QFontDatabase.families())
        for family in ("Noto Nastaliq Urdu", "Noto Naskh Arabic", "Segoe UI"):
            if family in available_fonts:
                return QFont(family, 18)
        return QFont("sans-serif", 18)

    def toggle_recording(self) -> None:
        if self.recording:
            self.stop_recording()
        else:
            self.start_recording()

    def start_recording(self) -> None:
        try:
            self.recognizer.start_recording()
        except MicrophoneError as error:
            QMessageBox.warning(self, "Microphone unavailable", str(error))
            self.status_label.setText("Microphone unavailable")
            return

        self.recording = True
        self.start_button.setEnabled(False)
        self.stop_button.setEnabled(True)
        self.status_label.setText("● Recording… Click Stop Recording when finished.")
        self.status_label.setStyleSheet("color: #ff6b73; font-weight: 600;")
        self.floating_button.set_recording(True)

    def stop_recording(self) -> None:
        if not self.recording:
            return

        self.recording = False
        self.start_button.setEnabled(False)
        self.stop_button.setEnabled(False)
        self.status_label.setStyleSheet("")
        self.status_label.setText("Transcribing…")
        self.floating_button.set_busy(True)

        try:
            audio_data = self.recognizer.stop_recording()
        except (MicrophoneError, RuntimeError) as error:
            self._finish_with_error(str(error))
            return

        Thread(
            target=self._transcribe_in_background,
            args=(audio_data,),
            daemon=True,
        ).start()

    def _transcribe_in_background(self, audio_data) -> None:
        try:
            text = self.recognizer.transcribe(audio_data)
        except RuntimeError as error:
            self.results.put(("error", str(error)))
        else:
            self.results.put(("text", text))

    def _process_results(self) -> None:
        try:
            result_type, result = self.results.get_nowait()
        except Empty:
            return

        if result_type == "error":
            self._finish_with_error(result)
            return

        existing_text = self.text_box.toPlainText().strip()
        separator = "\n" if existing_text else ""
        self.text_box.setPlainText(f"{existing_text}{separator}{result}")

        try:
            self.text_typer.type_text(result)
        except TextTypingError as error:
            self._finish_with_error(str(error))
            return

        self.status_label.setText("Transcription typed into the active text field")
        self.start_button.setEnabled(True)
        self.floating_button.set_busy(False)

    def _finish_with_error(self, message: str) -> None:
        self.status_label.setText("Ready to record")
        self.start_button.setEnabled(True)
        self.stop_button.setEnabled(False)
        self.floating_button.set_recording(False)
        QMessageBox.warning(self, "Transcription error", message)

    def closeEvent(self, event) -> None:
        self.floating_button.close()
        super().closeEvent(event)

    def copy_text(self) -> None:
        QApplication.clipboard().setText(self.text_box.toPlainText())
        self.status_label.setText("Text copied")
