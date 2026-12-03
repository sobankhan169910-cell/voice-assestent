import unittest

from action_router import INTENT_HANDLERS, route_action


class ActionRouterTests(unittest.TestCase):
    def test_registers_every_training_intent(self):
        self.assertEqual(
            set(INTENT_HANDLERS),
            {
                "search_file",
                "mobile_control",
                "open_app",
                "manage_file",
                "send_whatsapp",
                "play_youtube",
                "close_app",
                "system_control",
                "greeting_status",
            },
        )

    def test_routes_youtube_query_to_search_url(self):
        result = route_action(
            {
                "action": "play_youtube",
                "entities": {"query": "naat"},
                "requires_confirmation": False,
            }
        )

        self.assertEqual(
            result["url"],
            "https://www.youtube.com/results?search_query=naat",
        )
        self.assertEqual(result["execution_status"], "ready")

    def test_keeps_whatsapp_as_confirmation_gated_draft(self):
        result = route_action(
            {
                "action": "send_whatsapp",
                "entities": {"message": "hello"},
                "requires_confirmation": False,
            }
        )

        self.assertTrue(result["requires_confirmation"])
        self.assertEqual(result["execution_status"], "confirmation_required")
        self.assertEqual(result["url"], "https://wa.me/?text=hello")

    def test_does_not_execute_file_or_device_actions_before_configuration(self):
        result = route_action(
            {
                "action": "manage_file",
                "target": "pc",
                "requires_confirmation": False,
                "url": "https://example.com",
            }
        )

        self.assertTrue(result["requires_confirmation"])
        self.assertEqual(result["executor"], "windows")
        self.assertEqual(result["execution_status"], "confirmation_required")
        self.assertNotIn("url", result)


if __name__ == "__main__":
    unittest.main()
