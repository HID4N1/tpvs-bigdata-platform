import json
import re
import unittest

from pipelines.cdc_to_delta import SENSITIVE_KEY_PATTERN, redact_event


class CdcRedactionTests(unittest.TestCase):
    def test_removes_sensitive_values_and_preserves_cdc_fields(self):
        event = {
            "payload": {
                "op": "c",
                "source": {"table": "transactions"},
                "after": {
                    "id": "transaction-1",
                    "notes": "private text",
                    "admin_confirmation_reason": "private reason",
                },
            }
        }

        redacted = json.loads(redact_event(json.dumps(event)))

        self.assertEqual(redacted["payload"]["op"], "c")
        self.assertEqual(redacted["payload"]["after"]["id"], "transaction-1")
        self.assertNotIn("notes", redacted["payload"]["after"])
        self.assertNotIn(
            "admin_confirmation_reason", redacted["payload"]["after"]
        )

    def test_drops_mission_event_metadata(self):
        event = {"payload": {"after": {"metadata": {"free_text": "private"}}}}

        redacted = json.loads(redact_event(json.dumps(event)))

        self.assertNotIn("metadata", redacted["payload"]["after"])

    def test_detects_nested_sensitive_values_for_safe_fallback(self):
        event = {
            "payload": {
                "after": {
                    "metadata": {
                        "details": {"private_note": "private"},
                    }
                }
            }
        }

        self.assertRegex(json.dumps(event), re.compile(SENSITIVE_KEY_PATTERN))


if __name__ == "__main__":
    unittest.main()
