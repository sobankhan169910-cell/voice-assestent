import ctypes
import os
from ctypes import wintypes


class TextTypingError(RuntimeError):
    """Raised when Windows cannot type a transcription into the active field."""


ULONG_PTR = ctypes.c_size_t


class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class _HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    ]


class _INPUTUNION(ctypes.Union):
    _fields_ = [
        ("mi", _MOUSEINPUT),
        ("ki", _KEYBDINPUT),
        ("hi", _HARDWAREINPUT),
    ]


class _INPUT(ctypes.Structure):
    _anonymous_ = ("union",)
    _fields_ = [
        ("type", wintypes.DWORD),
        ("union", _INPUTUNION),
    ]


INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004


class WindowsTextTyper:
    """Type Unicode text into the currently focused Windows text field."""

    def type_text(self, text: str) -> None:
        if os.name != "nt":
            raise TextTypingError("Automatic text entry is supported on Windows only.")
        if not text:
            return

        try:
            encoded = text.encode("utf-16-le")
        except UnicodeEncodeError as error:
            raise TextTypingError(
                "The transcription contains invalid Unicode and cannot be typed."
            ) from error
        code_units = [
            encoded[index] | encoded[index + 1] << 8
            for index in range(0, len(encoded), 2)
        ]
        inputs = (_INPUT * (len(code_units) * 2))()
        for index, code_unit in enumerate(code_units):
            key_down = inputs[index * 2]
            key_down.type = INPUT_KEYBOARD
            key_down.ki.wScan = code_unit
            key_down.ki.dwFlags = KEYEVENTF_UNICODE

            key_up = inputs[index * 2 + 1]
            key_up.type = INPUT_KEYBOARD
            key_up.ki.wScan = code_unit
            key_up.ki.dwFlags = KEYEVENTF_UNICODE | KEYEVENTF_KEYUP

        try:
            user32 = ctypes.WinDLL("user32", use_last_error=True)
        except OSError as error:
            raise TextTypingError(f"Could not access the Windows input API: {error}") from error
        send_input = user32.SendInput
        send_input.argtypes = (
            wintypes.UINT,
            ctypes.POINTER(_INPUT),
            ctypes.c_int,
        )
        send_input.restype = wintypes.UINT

        inserted = send_input(len(inputs), inputs, ctypes.sizeof(_INPUT))
        if inserted != len(inputs):
            if inserted < len(inputs) and inserted % 2:
                ctypes.set_last_error(0)
                send_input(
                    1,
                    ctypes.cast(
                        ctypes.byref(inputs, inserted * ctypes.sizeof(_INPUT)),
                        ctypes.POINTER(_INPUT),
                    ),
                    ctypes.sizeof(_INPUT),
                )
            error_code = ctypes.get_last_error()
            detail = ctypes.FormatError(error_code).strip() if error_code else "Windows rejected some keystrokes."
            raise TextTypingError(
                f"Could not type the complete transcription ({inserted} of "
                f"{len(inputs)} keystrokes inserted). {detail}"
            )
