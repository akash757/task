import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
from src.inbox_assistant import appointment_has_ended, appointment_window_is_open, process_data, redact


DATA_PATH = Path(__file__).parents[1] / "data" / "client-inbox.json"


class InboxAssistantTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(DATA_PATH.read_text(encoding="utf-8-sig"))

    def test_processes_all_emails_and_matches_exact_ticket_ids(self):
        results = process_data(self.data)
        self.assertEqual(len(results), 24)
        by_email = {result["email_id"]: result for result in results}
        self.assertTrue(by_email["m05"]["ticket_match"])
        self.assertEqual(by_email["m14"]["ticket_id"], "SR-4011")
        self.assertFalse(by_email["m14"]["ticket_match"])
        self.assertTrue(by_email["m14"]["needs_human_review"])

    def test_sensitive_values_are_redacted_from_body_subject_and_reply(self):
        by_email = {result["email_id"]: result for result in process_data(self.data)}
        for item in (by_email["m03"], by_email["m08"]):
            combined = item["subject"] + " " + item["customer_email"] + " " + item["suggested_reply"]
            self.assertNotIn("90000 11223", combined)
            self.assertNotIn("4521 8890 1234", combined)
        self.assertEqual(redact("Call +91 90000 11223"), "Call [redacted]")

    def test_safety_and_same_day_future_visit_is_not_stale(self):
        by_email = {result["email_id"]: result for result in process_data(self.data)}
        self.assertEqual(by_email["m11"]["category"], "safety_concern")
        self.assertTrue(by_email["m11"]["needs_human_review"])
        self.assertFalse(appointment_has_ended(
            {"visit_date": "2026-12-11", "slot": "10:00-13:00"},
            {"received": "2026-12-11T08:02:00+05:30"},
        ))

    def test_appointment_is_stale_after_slot_ends_and_unparseable_slot_is_unknown(self):
        ticket = {"visit_date": "2026-12-11", "slot": "10:00-13:00"}
        self.assertTrue(appointment_has_ended(ticket, {"received": "2026-12-11T14:00:00+05:30"}))
        self.assertFalse(appointment_has_ended(
            {"visit_date": "2026-12-11", "slot": "morning"},
            {"received": "2026-12-11T14:00:00+05:30"},
        ))
        self.assertTrue(appointment_window_is_open(ticket, {"received": "2026-12-11T12:22:00+05:30"}))

    def test_unassigned_and_awaiting_part_are_escalated_without_confirming_date(self):
        by_email = {result["email_id"]: result for result in process_data(self.data)}
        for email_id in ("m04", "m10"):
            item = by_email[email_id]
            self.assertTrue(item["needs_human_review"])
            self.assertIn("visit date", item["suggested_reply"])
            self.assertNotIn("scheduled for", item["suggested_reply"])

    def test_actual_export_date_is_used_in_reply(self):
        data = json.loads(json.dumps(self.data))
        data["open_tickets_export"]["exported_at"] = "2026-12-10T23:30:00+05:30"
        result = next(item for item in process_data(data) if item["email_id"] == "m05")
        self.assertIn("exported 2026-12-10", result["suggested_reply"])

    def test_latest_duplicate_ticket_message_is_grouped_and_escalated(self):
        by_email = {result["email_id"]: result for result in process_data(self.data)}
        latest = by_email["m15"]
        self.assertEqual(latest["thread_email_ids"], ["m01", "m07", "m15"])
        self.assertTrue(latest["needs_human_review"])
        self.assertIn("I took the day off", latest["suggested_reply"])
        self.assertIn("still expected within the scheduled window", latest["suggested_reply"])
        self.assertNotIn("verify whether the visit took place", latest["suggested_reply"])


if __name__ == "__main__":
    unittest.main()
