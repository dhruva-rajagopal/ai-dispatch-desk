"""
test_demo_page.py: checks the Teams-style demo page (docs/demo/index.html) is built correctly.

Run from the project folder:
    python3 -m evals.test_demo_page

The page is built fresh in memory (the file on disk is not touched) and checked for:
  - the "Synthetic data - fictional company Acme Global Foods" label
  - all 20 conversations, each with chat messages, agent-to-agent messages and a timeline
  - PING009 showing the dispatcher alert (02:18) and team lead alert (02:23)
  - NO external files: no scripts, styles, fonts or images loaded from the internet
"""

import json
import re
import unittest

from src.demo_page import SYNTHETIC_LABEL, build_demo_page
from src.simulate_day import compute_kpis, run_all


class TestDemoPage(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        runs = run_all()
        cls.page = build_demo_page(runs, compute_kpis(runs))
        match = re.search(r'<script type="application/json" id="desk-data">(.*?)</script>', cls.page, re.S)
        cls.data = json.loads(match.group(1))

    def test_synthetic_data_label_is_shown(self):
        self.assertIn(SYNTHETIC_LABEL, self.page)
        self.assertIn("Acme Global Foods", self.page)

    def test_all_20_conversations_are_included(self):
        self.assertEqual(len(self.data), 20)
        for c in self.data:
            with self.subTest(ping=c["id"]):
                self.assertGreaterEqual(len(c["chat"]), 2, "user message + agent reply")
                self.assertGreaterEqual(len(c["agents"]), 2, "request to and reply from the Roster Agent")
                self.assertTrue(any(e["type"] == "assign" for e in c["timeline"]), "assignment on the timeline")

    def test_ping009_timeline_shows_both_alerts(self):
        c = next(x for x in self.data if x["id"] == "PING009")
        alerts = [(e["type"], e["time"][:5]) for e in c["timeline"] if e["type"] in ("dispatcher", "lead")]
        self.assertEqual(alerts, [("dispatcher", "02:18"), ("lead", "02:23")])

    def test_kpi_strip_is_present(self):
        for label in ("First reply by the agent", "Auto-assigned", "Escalated to dispatcher",
                      "Escalated to team lead", "Misroutes"):
            with self.subTest(kpi=label):
                self.assertIn(label, self.page)

    def test_page_loads_nothing_from_the_internet(self):
        external = [
            r'<script[^>]+src=',                      # external JavaScript
            r'<link[^>]+href=',                       # external stylesheets / fonts
            r'<img[^>]+src=["\']?(?:https?:)?//',     # images from other sites
            r'@import',                               # CSS imports
            r'url\(\s*["\']?(?:https?:)?//',          # CSS background/font URLs
        ]
        for pattern in external:
            with self.subTest(pattern=pattern):
                self.assertIsNone(re.search(pattern, self.page, re.I))

    def test_messages_cannot_break_out_of_the_data_block(self):
        data_block = self.page.split('id="desk-data">', 1)[1].split("</script>", 1)[0]
        self.assertNotIn("</", data_block)


if __name__ == "__main__":
    unittest.main(verbosity=2)
