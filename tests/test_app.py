import json
import unittest

from app import app


class FlaskPwaTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def test_home_serves_mic_and_transcription_controls(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b'id="mic-toggle"', response.data)
        self.assertIn(b'id="transcription"', response.data)
        self.assertIn(b"Copy Text", response.data)
        self.assertIn(b"Clear Text", response.data)
        self.assertEqual(
            response.headers["Permissions-Policy"],
            "microphone=(self)",
        )

    def test_manifest_includes_install_metadata_and_icons(self):
        response = self.client.get("/static/manifest.json")
        manifest = json.loads(response.get_data(as_text=True))
        response.close()

        self.assertEqual(response.status_code, 200)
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
        response.close()

    def test_web_speech_api_uses_urdu_pakistan_locale(self):
        response = self.client.get("/static/app.js")
        body = response.get_data()

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"window.SpeechRecognition", body)
        self.assertIn(b'recognition.lang = "ur-PK"', body)
        self.assertIn(b"Web Speech API", body)
        response.close()


if __name__ == "__main__":
    unittest.main()
