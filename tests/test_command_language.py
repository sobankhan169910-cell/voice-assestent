import unittest

from command_language import is_supported_command_script


class CommandLanguageTests(unittest.TestCase):
    def test_accepts_latin_script_commands_and_urls(self):
        self.assertTrue(is_supported_command_script("Open Chrome"))
        self.assertTrue(is_supported_command_script("WhatsApp par message bhejo"))
        self.assertTrue(
            is_supported_command_script("Open this page https://example.com")
        )

    def test_rejects_arabic_script_or_empty_commands(self):
        for command in (
            "یوٹیوب کھولو",
            "Open یوٹیوب",
            "https://example.com",
            "",
        ):
            with self.subTest(command=command):
                self.assertFalse(is_supported_command_script(command))


if __name__ == "__main__":
    unittest.main()
