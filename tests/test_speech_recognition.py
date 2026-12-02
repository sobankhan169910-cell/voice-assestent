import unittest
from unittest.mock import patch

import speech_recognition as sr

from src.speech_recognition import TranscriptionError, UrduSpeechRecognizer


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


if __name__ == "__main__":
    unittest.main()
