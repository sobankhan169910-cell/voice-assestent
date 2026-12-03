import json
import unittest
from unittest.mock import Mock, patch

from app import TrainingDataError, app
from speech_output import SpeechOutputError


class FlaskPwaTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def test_home_serves_mic_and_command_console(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b'id="mic-toggle"', response.data)
        self.assertIn(b'id="last-command"', response.data)
        self.assertIn(b'id="parsed-action"', response.data)
        self.assertIn(b'id="action-log-list"', response.data)
        self.assertIn(b'id="text-command-form"', response.data)
        self.assertIn(b'id="text-command-input"', response.data)
        self.assertIn(b'id="response-audio"', response.data)
        self.assertNotIn(b"<textarea", response.data)
        self.assertIn(b'lang="en"', response.data)
        self.assertIn(b"Start listening", response.data)
        self.assertIn(b"ACTION STATUS", response.data)
        self.assertEqual(
            response.headers["Permissions-Policy"],
            "microphone=(self)",
        )

    def test_command_api_processes_command_with_local_classifier(self):
        classifier_result = {
            "command": "Search YouTube for naat",
            "action": "play_youtube",
            "target": "pc_or_mobile",
            "entities": {"query": "naat"},
            "requires_confirmation": False,
            "confidence": 0.92,
            "status": "Play youtube recognized locally.",
            "url": "https://www.youtube.com/results?search_query=naat",
        }
        processor = Mock()
        processor.process.return_value = classifier_result
        with patch("app.get_command_processor", return_value=processor), patch(
            "app.create_speech_audio",
            return_value=b"wav bytes",
        ) as create_speech_audio:
            response = self.client.post(
                "/api/command",
                json={"command": "Search YouTube for naat"},
            )

        self.assertEqual(response.status_code, 200)
        result = response.get_json()
        self.assertEqual(result["action"], "play_youtube")
        self.assertEqual(result["command"], "Search YouTube for naat")
        self.assertEqual(result["target"], "pc_or_mobile")
        self.assertEqual(result["entities"], {"query": "naat"})
        self.assertEqual(result["url"], classifier_result["url"])
        self.assertEqual(result["execution_status"], "ready")
        self.assertEqual(result["audio_base64"], "d2F2IGJ5dGVz")
        processor.process.assert_called_once_with("Search YouTube for naat")
        create_speech_audio.assert_called_once_with(
            "Opening YouTube results."
        )
        self.assertEqual(response.headers["Cache-Control"], "no-store")

    def test_command_api_allows_https_url_with_supported_text(self):
        command = "Open this page https://example.com"
        processor = Mock()
        processor.process.return_value = {
            "command": command,
            "action": "open_app",
            "target": "pc",
            "entities": {"app_name": "browser"},
            "requires_confirmation": False,
            "confidence": 0.81,
            "status": "Open app recognized locally.",
        }
        with patch("app.get_command_processor", return_value=processor), patch(
            "app.create_speech_audio",
            return_value=b"wav bytes",
        ):
            response = self.client.post("/api/command", json={"command": command})

        self.assertEqual(response.status_code, 200)
        processor.process.assert_called_once_with(command)

    def test_command_api_sends_roman_urdu_to_local_classifier(self):
        command = "mobile par Chrome open karo"
        processor = Mock()
        processor.process.return_value = {
            "command": command,
            "action": "mobile_control",
            "target": "mobile",
            "entities": {"app_name": "Chrome"},
            "requires_confirmation": False,
            "confidence": 0.88,
            "status": "Mobile control recognized locally.",
        }
        with patch("app.get_command_processor", return_value=processor), patch(
            "app.create_speech_audio",
            return_value=b"wav bytes",
        ):
            response = self.client.post("/api/command", json={"command": command})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["action"], "mobile_control")
        processor.process.assert_called_once_with(command)

    def test_command_api_keeps_text_when_speech_output_is_unavailable(self):
        processor = Mock()
        processor.process.return_value = {
            "command": "Tell me a short fact",
            "action": "greeting_status",
            "target": "pc",
            "entities": {},
            "requires_confirmation": False,
            "confidence": 0.83,
            "status": "Greeting status recognized locally.",
        }
        with patch("app.get_command_processor", return_value=processor), patch(
            "app.create_speech_audio",
            side_effect=SpeechOutputError("The host speech engine could not create audio."),
        ):
            response = self.client.post(
                "/api/command",
                json={"command": "Tell me a short fact"},
            )

        self.assertEqual(response.status_code, 200)
        result = response.get_json()
        self.assertEqual(result["status"], "Greeting status recognized locally.")
        self.assertEqual(
            result["audio_error"],
            "The host speech engine could not create audio.",
        )
        self.assertNotIn("audio_base64", result)

    def test_command_api_rejects_urdu_script_and_accepts_roman_urdu(self):
        with patch("app.get_command_processor") as get_command_processor:
            response = self.client.post(
                "/api/command",
                json={"command": "یوٹیوب کھولو"},
            )

        self.assertEqual(response.status_code, 200)
        result = response.get_json()
        self.assertEqual(result["action"], "unrecognized")
        self.assertEqual(result["command"], "Unsupported script rejected.")
        self.assertEqual(
            result["status"],
            "Please use English or Roman Urdu in Latin script.",
        )
        get_command_processor.assert_not_called()

    def test_command_api_reports_missing_training_data(self):
        with patch(
            "app.get_command_processor",
            side_effect=TrainingDataError("Training workbook is unavailable."),
        ):
            response = self.client.post(
                "/api/command",
                json={"command": "Search YouTube for naat"},
            )

        self.assertEqual(response.status_code, 503)
        self.assertEqual(
            response.get_json()["error"],
            "Training workbook is unavailable.",
        )

    def test_command_api_reports_missing_classifier_dependencies(self):
        original_import = __import__

        def import_without_classifier(name, *args, **kwargs):
            if name == "command_nlu":
                raise ModuleNotFoundError("No module named 'sklearn'")
            return original_import(name, *args, **kwargs)

        with patch("builtins.__import__", side_effect=import_without_classifier):
            home_response = self.client.get("/")
            response = self.client.post(
                "/api/command",
                json={"command": "Search YouTube for naat"},
            )

        self.assertEqual(home_response.status_code, 200)
        self.assertEqual(response.status_code, 503)
        self.assertIn("openpyxl and scikit-learn", response.get_json()["error"])

    def test_command_api_rejects_empty_or_invalid_payloads(self):
        invalid_json = self.client.post(
            "/api/command",
            data="not json",
            content_type="application/json",
        )
        empty_command = self.client.post("/api/command", json={"command": "  "})

        self.assertEqual(invalid_json.status_code, 400)
        self.assertEqual(empty_command.status_code, 400)
        self.assertIn("error", invalid_json.get_json())

    def test_manifest_includes_install_metadata_and_icons(self):
        response = self.client.get("/static/manifest.json")
        manifest = json.loads(response.get_data(as_text=True))
        response.close()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(manifest["name"], "NOVA AI Voice Commands")
        self.assertEqual(manifest["lang"], "en")
        self.assertEqual(manifest["start_url"], "/")
        self.assertEqual(manifest["display"], "standalone")
        self.assertEqual(
            {icon["sizes"] for icon in manifest["icons"]},
            {"192x192", "512x512"},
        )
        self.assertTrue(
            all(icon["src"].startswith("/static/icons/") for icon in manifest["icons"])
        )

    def test_service_worker_has_root_scope_and_caches_static_assets(self):
        response = self.client.get("/service-worker.js")
        body = response.get_data()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Service-Worker-Allowed"], "/")
        self.assertIn(b"/static/app.js", body)
        self.assertIn(b'caches.open(CACHE_NAME)', body)
        self.assertIn(b"voice-command-console-v16", body)
        response.close()

    def test_web_speech_api_uses_english_locale(self):
        response = self.client.get("/static/app.js")
        body = response.get_data()

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"window.SpeechRecognition", body)
        self.assertIn(b'recognition.lang = "en-US"', body)
        self.assertIn(b'fetch("/api/command"', body)
        self.assertIn(b'textCommandForm.addEventListener("submit"', body)
        self.assertIn(b"audio_base64", body)
        self.assertIn(b"Start listening", body)
        response.close()


if __name__ == "__main__":
    unittest.main()
