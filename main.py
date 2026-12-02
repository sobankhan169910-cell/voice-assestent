from PySide6.QtWidgets import QApplication

from src.gui import UrduVoiceTypingWindow


def main() -> None:
    app = QApplication([])
    window = UrduVoiceTypingWindow()
    window.show()
    window.floating_button.show()
    app.exec()


if __name__ == "__main__":
    main()
