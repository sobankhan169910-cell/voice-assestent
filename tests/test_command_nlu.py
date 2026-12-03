import tempfile
import unittest
from pathlib import Path

from openpyxl import Workbook

from action_router import route_action
from command_nlu import LocalCommandProcessor, TrainingDataError


def training_examples():
    rows = []
    app_commands = (
        ("open Chrome", "Chrome"),
        ("please open Firefox", "Firefox"),
        ("open Calculator", "Calculator"),
        ("start Notepad", "Notepad"),
        ("launch Edge", "Edge"),
        ("please launch Paint", "Paint"),
        ("open Chrome app", "Chrome"),
        ("start Calculator app", "Calculator"),
    )
    for index, (utterance, app_name) in enumerate(app_commands):
        rows.append(
            {
                "utterance": utterance,
                "intent": "open_app",
                "entities": f"app_name:{app_name}",
                "target_device": "pc" if index % 2 else "pc_or_mobile",
                "requires_confirmation": "no",
            }
        )

    youtube_commands = (
        ("play jazz on youtube", "jazz"),
        ("play lofi beats on youtube", "lofi beats"),
        ("youtube play rain sounds", "rain sounds"),
        ("search youtube for classical music", "classical music"),
        ("youtube search synthwave", "synthwave"),
        ("play relaxing piano on youtube", "relaxing piano"),
        ("YouTube pe folk music chala do", "folk music"),
        ("search youtube for nature sounds", "nature sounds"),
    )
    for index, (utterance, query) in enumerate(youtube_commands):
        rows.append(
            {
                "utterance": utterance,
                "intent": "play_youtube",
                "entities": f"query:{query}",
                "target_device": "pc_or_mobile" if index % 2 else "mobile",
                "requires_confirmation": "no",
            }
        )

    whatsapp_commands = (
        ("send WhatsApp message to Alice: hello there", "Alice", "hello there"),
        ("WhatsApp Bob a message saying meeting at six", "Bob", "meeting at six"),
        ("message Charlie on WhatsApp: call me later", "Charlie", "call me later"),
        ("send WhatsApp to Dana saying I am on my way", "Dana", "I am on my way"),
        ("WhatsApp message to Erin: thank you", "Erin", "thank you"),
        ("tell Frank on WhatsApp: see you soon", "Frank", "see you soon"),
        ("send a WhatsApp message to Grace: happy birthday", "Grace", "happy birthday"),
        ("WhatsApp Henry: running late", "Henry", "running late"),
    )
    for index, (utterance, contact, message) in enumerate(whatsapp_commands):
        rows.append(
            {
                "utterance": utterance,
                "intent": "send_whatsapp",
                "entities": f"contact:{contact}|message:{message}",
                "target_device": "mobile" if index % 2 else "pc_or_mobile",
                "requires_confirmation": "yes",
            }
        )
    return rows


def write_workbook(path, rows):
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.append(
        [
            "utterance",
            "intent",
            "entities",
            "target_device",
            "requires_confirmation",
        ]
    )
    for row in rows:
        worksheet.append(
            [
                row["utterance"],
                row["intent"],
                row["entities"],
                row["target_device"],
                row["requires_confirmation"],
            ]
        )
    workbook.save(path)


class LocalCommandNluTests(unittest.TestCase):
    def test_trains_intents_entities_and_action_metadata_from_workbook(self):
        with tempfile.TemporaryDirectory() as directory:
            workbook_path = Path(directory) / "commands.xlsx"
            write_workbook(workbook_path, training_examples())
            processor = LocalCommandProcessor.from_xlsx(workbook_path)

        app_result = route_action(processor.process("open Chrome app"))
        youtube_result = route_action(processor.process("YouTube pe naat chala do"))
        whatsapp_result = route_action(
            processor.process("send WhatsApp message to Alice: hello there")
        )

        self.assertEqual(app_result["action"], "open_app")
        self.assertEqual(app_result["entities"], {"app_name": "Chrome"})
        self.assertEqual(app_result["target"], "pc_or_mobile")
        self.assertFalse(app_result["requires_confirmation"])

        self.assertEqual(youtube_result["action"], "play_youtube")
        self.assertEqual(youtube_result["entities"], {"query": "naat"})
        self.assertEqual(
            youtube_result["url"],
            "https://www.youtube.com/results?search_query=naat",
        )
        youtube_home_result = route_action(processor.process("open youtube"))
        self.assertEqual(youtube_home_result["action"], "play_youtube")
        self.assertEqual(
            youtube_home_result["url"],
            "https://www.youtube.com/",
        )
        self.assertEqual(youtube_home_result["status"], "Opening YouTube.")

        self.assertEqual(whatsapp_result["action"], "send_whatsapp")
        self.assertEqual(
            whatsapp_result["entities"],
            {"contact": "Alice", "message": "hello there"},
        )
        self.assertTrue(whatsapp_result["requires_confirmation"])
        self.assertIn("Confirm before sending", whatsapp_result["status"])
        self.assertEqual(
            whatsapp_result["url"],
            "https://wa.me/?text=hello%20there",
        )

    def test_reports_missing_or_invalid_training_workbook(self):
        with tempfile.TemporaryDirectory() as directory:
            missing_path = Path(directory) / "missing.xlsx"
            with self.assertRaisesRegex(TrainingDataError, "could not be opened"):
                LocalCommandProcessor.from_xlsx(missing_path)

            workbook_path = Path(directory) / "incomplete.xlsx"
            workbook = Workbook()
            workbook.active.append(["utterance", "intent"])
            workbook.save(workbook_path)

            with self.assertRaisesRegex(
                TrainingDataError,
                "missing required columns",
            ):
                LocalCommandProcessor.from_xlsx(workbook_path)


if __name__ == "__main__":
    unittest.main()
