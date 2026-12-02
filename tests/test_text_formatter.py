import unittest

from src.text_formatter import (
    UrduScriptError,
    ensure_urdu_script,
    format_urdu_text,
)


class UrduTextFormatterTests(unittest.TestCase):
    def test_normalizes_spacing_and_adds_urdu_full_stop(self) -> None:
        self.assertEqual(
            format_urdu_text("  یار،   میں کل کالج نہیں آ سکوں گا  "),
            "یار، میں کل کالج نہیں آ سکوں گا۔",
        )

    def test_keeps_existing_urdu_question_mark(self) -> None:
        self.assertEqual(format_urdu_text("آپ کیسے ہیں؟"), "آپ کیسے ہیں؟")

    def test_rejects_latin_or_devanagari_letters(self) -> None:
        for text in ("hello اردو", "नमस्ते"):
            with self.subTest(text=text):
                with self.assertRaises(UrduScriptError):
                    ensure_urdu_script(text)

    def test_rejects_text_without_urdu_script(self) -> None:
        with self.assertRaises(UrduScriptError):
            ensure_urdu_script("123 !")


if __name__ == "__main__":
    unittest.main()
