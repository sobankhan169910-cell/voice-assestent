import unittest
from unittest.mock import Mock, patch

import speech_recognition as sr

import src.speech_recognition as speech_module
from src.speech_recognition import (
    MicrophoneError,
    TranscriptionError,
    UrduSpeechRecognizer,
)


class UrduSpeechRecognitionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.recognizer = UrduSpeechRecognizer()
        self.audio = sr.AudioData(b"\x00\x00", 16_000, 2)

    @patch("src.speech_recognition.sr.Recognizer.recognize_google")
    def test_requests_urdu_pakistan_and_formats_result(self, recognize) -> None:
        recognize.return_value = "سلام دنیا"

        result = self.recognizer.transcribe(self.audio)

        self.assertEqual(result, "سلام دنیا۔")
        recognize.assert_called_once_with(self.audio, language="ur-PK")

    @patch("src.speech_recognition.sr.Recognizer.recognize_google")
    def test_does_not_return_non_urdu_script(self, recognize) -> None:
        recognize.return_value = "नमस्ते"

        with self.assertRaises(TranscriptionError):
            self.recognizer.transcribe(self.audio)

    def test_microphone_start_reports_missing_optional_sounddevice(self) -> None:
        with patch("src.speech_recognition.sd", None):
            with self.assertRaisesRegex(MicrophoneError, "sounddevice"):
                self.recognizer.start_recording()

    def test_transcription_still_works_without_sounddevice(self) -> None:
        with (
            patch("src.speech_recognition.sd", None),
            patch(
                "src.speech_recognition.sr.Recognizer.recognize_google",
                return_value="سلام دنیا",
            ) as recognize,
        ):
            result = self.recognizer.transcribe(self.audio)

        self.assertEqual(result, "سلام دنیا۔")
        recognize.assert_called_once_with(self.audio, language="ur-PK")

    @unittest.skipIf(speech_module.sd is None, "sounddevice is not installed")
    def test_desktop_recording_path_still_works_with_sounddevice(self) -> None:
        stream = Mock()
        audio_input = Mock()
        copied_audio = Mock()
        copied_audio.tobytes.return_value = b"\x00\x00"
        audio_input.copy.return_value = copied_audio

        with patch.object(speech_module.sd, "InputStream", return_value=stream):
            self.recognizer.start_recording()
            self.recognizer._audio_callback(audio_input, 1, None, None)
            audio = self.recognizer.stop_recording()

        self.assertEqual(audio.frame_data, b"\x00\x00")
        stream.start.assert_called_once()
        stream.stop.assert_called_once()
        stream.close.assert_called_once()

    def test_server_imports_when_sounddevice_is_not_installed(self) -> None:
        import subprocess
        import sys

        script = """
import importlib.abc
import sys

class BlockSoundDevice(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname == "sounddevice":
            raise ModuleNotFoundError("sounddevice intentionally blocked")

sys.meta_path.insert(0, BlockSoundDevice())
import server
import src.speech_recognition as speech
assert speech.sd is None
assert server.app is not None
"""
        subprocess.run(
            [sys.executable, "-c", script],
            check=True,
            capture_output=True,
            text=True,
        )


if __name__ == "__main__":
    unittest.main()
