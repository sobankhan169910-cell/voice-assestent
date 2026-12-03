import unittest
from io import BytesIO
from unittest.mock import patch

from speech_output import SpeechOutputError, create_speech_audio


class SpeechOutputTests(unittest.TestCase):
    def test_creates_mp3_audio_with_gtts_and_returns_its_bytes(self):
        expected_audio = b"ID3-test-mp3-data"
        with patch("speech_output.gTTS") as gtts:
            gtts.return_value.write_to_fp.side_effect = (
                lambda output: output.write(expected_audio)
            )
            audio = create_speech_audio("A spoken response.")

        self.assertEqual(audio, expected_audio)
        gtts.assert_called_once_with(text="A spoken response.", lang="en")
        gtts.return_value.write_to_fp.assert_called_once()

    def test_reports_when_gtts_cannot_create_audio(self):
        with patch("speech_output.gTTS") as gtts:
            gtts.side_effect = ValueError("Invalid text")
            with self.assertRaisesRegex(SpeechOutputError, "could not create audio"):
                create_speech_audio("A spoken response.")

    def test_reports_when_gtts_is_not_installed(self):
        with patch("speech_output.gTTS", None):
            with self.assertRaisesRegex(SpeechOutputError, "gTTS is not installed"):
                create_speech_audio("A spoken response.")


if __name__ == "__main__":
    unittest.main()
