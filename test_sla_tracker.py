import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

import sla_tracker as app

HEADER = "ticket_id,priority,opened_at,first_response_at,resolved_at\n"
NOW = "2026-01-10T10:00:00+04:00"

class SLATests(unittest.TestCase):
    def run_report(self, body, when=NOW, warn=30):
        return app.report(app.tickets(io.StringIO(HEADER + body)), app.timestamp(when), warn)

    def test_expires_timely_and_late_responses(self):
        rows = self.run_report(
            "HD-1,P1,2026-01-10T09:30:00+04:00,,\n"
            "HD-2,P1,2026-01-10T09:00:00+04:00,2026-01-10T09:15:00+04:00,2026-01-10T09:50:00+04:00\n"
            "HD-3,P1,2026-01-10T09:35:00+04:00,2026-01-10T09:55:01+04:00,\n"
        )
        self.assertEqual([row["ticket_id"] for row in rows], ["HD-1", "HD-3", "HD-2"])
        self.assertEqual(rows[0]["response"]["minutes_late"], 15)
        self.assertEqual(rows[1]["response"]["minutes_late"], 6)
        self.assertEqual(rows[2]["response"]["status"], "met")
        self.assertFalse(rows[2]["open"])

    def test_as_of_ignores_future_responses_and_tickets(self):
        rows = self.run_report(
            "HD-1,P2,2026-01-10T09:40:00+04:00,2026-01-10T10:05:00+04:00,\n"
            "HD-2,P1,2026-01-10T10:05:00+04:00,,\n")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["response"]["status"], "pending")

    def test_resolution_uses_utc_and_flags_deadline_warning(self):
        [row] = self.run_report("HD-9,P1,2026-01-10T02:15:00Z,2026-01-10T02:16:00Z,\n")
        self.assertEqual(row["resolution"]["due_at"], "2026-01-10T06:15:00+00:00")
        self.assertEqual(row["resolution"]["status"], "due_soon")

    def test_invalid_history_and_duplicate_id_get_line_numbers(self):
        with self.assertRaisesRegex(ValueError, "line 2"):
            self.run_report("HD-1,P1,2026-01-10T09:00:00+04:00,,2026-01-10T09:10:00+04:00\n")
        repeated = "HD-1,P2,2026-01-10T09:00:00+04:00,,\n"
        with self.assertRaisesRegex(ValueError, "line 3"):
            self.run_report(repeated * 2)

    def test_cli_breach_filter_and_errors(self):
        source = HEADER + "HD-1,P1,2026-01-10T09:00:00+04:00,,\n"
        output, err = io.StringIO(), io.StringIO()
        with patch("sys.stdin", io.StringIO(source)), redirect_stdout(output):
            self.assertEqual(app.main(["-", "--now", NOW, "--json", "--breaches-only"]), 0)
        self.assertEqual(json.loads(output.getvalue())[0]["ticket_id"], "HD-1")
        with patch("sys.stdin", io.StringIO(source)), redirect_stderr(err):
            self.assertEqual(app.main(["-", "--now", "2026-01-10T10:00:00"]), 2)
        self.assertIn("UTC offset", err.getvalue())

if __name__ == "__main__":
    unittest.main()
