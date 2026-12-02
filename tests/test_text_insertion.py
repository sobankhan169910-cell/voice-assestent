import os
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from src.text_insertion import (
    KEYEVENTF_KEYUP,
    KEYEVENTF_UNICODE,
    TextTypingError,
    WindowsTextTyper,
)


@unittest.skipUnless(os.name == "nt", "Windows SendInput is only available on Windows")
class WindowsTextTyperTests(unittest.TestCase):
    def test_sends_unicode_and_surrogate_pairs(self) -> None:
        send_input = Mock(return_value=8)
        user32 = SimpleNamespace(SendInput=send_input)
        with patch("src.text_insertion.ctypes.WinDLL", return_value=user32):
            WindowsTextTyper().type_text("Aا😀")

        inputs = send_input.call_args.args[1]
        self.assertEqual(send_input.call_args.args[0], 8)
        self.assertEqual(
            [inputs[index].ki.wScan for index in range(0, 8, 2)],
            [ord("A"), ord("ا"), 0xD83D, 0xDE00],
        )
        self.assertEqual(
            [inputs[index].ki.dwFlags for index in range(0, 8, 2)],
            [KEYEVENTF_UNICODE] * 4,
        )
        self.assertEqual(
            [inputs[index].ki.dwFlags for index in range(1, 8, 2)],
            [KEYEVENTF_UNICODE | KEYEVENTF_KEYUP] * 4,
        )

    def test_reports_rejected_input(self) -> None:
        send_input = Mock(return_value=0)
        user32 = SimpleNamespace(SendInput=send_input)
        with (
            patch("src.text_insertion.ctypes.WinDLL", return_value=user32),
            patch("src.text_insertion.ctypes.get_last_error", return_value=0),
        ):
            with self.assertRaisesRegex(TextTypingError, "0 of 2 keystrokes"):
                WindowsTextTyper().type_text("ا")

    def test_releases_a_key_when_windows_inserts_a_partial_input(self) -> None:
        send_input = Mock(side_effect=[1, 1])
        user32 = SimpleNamespace(SendInput=send_input)
        with (
            patch("src.text_insertion.ctypes.WinDLL", return_value=user32),
            patch("src.text_insertion.ctypes.get_last_error", return_value=0),
        ):
            with self.assertRaises(TextTypingError):
                WindowsTextTyper().type_text("ا")

        recovery_input = send_input.call_args.args[1].contents
        self.assertEqual(recovery_input.ki.wScan, ord("ا"))
        self.assertEqual(
            recovery_input.ki.dwFlags,
            KEYEVENTF_UNICODE | KEYEVENTF_KEYUP,
        )


if __name__ == "__main__":
    unittest.main()
