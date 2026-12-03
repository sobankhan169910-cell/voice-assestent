import unittest

from android_app.urdu_text import format_urdu_transcript


class UrduTranscriptFormattingTests(unittest.TestCase):
    def test_collapses_whitespace_without_rewriting_urdu(self):
        self.assertEqual(
            format_urdu_transcript("  سلام   دنیا۔\nآپ کیسے ہیں؟ "),
            "سلام دنیا۔ آپ کیسے ہیں؟",
        )

    def test_rejects_empty_and_non_urdu_script_results(self):
        for text in ("", "hello Urdu", "hello اردو", "नमस्ते", "123 !!!"):
            with self.subTest(text=text):
                with self.assertRaises(ValueError):
                    format_urdu_transcript(text)


if __name__ == "__main__":
    unittest.main()
