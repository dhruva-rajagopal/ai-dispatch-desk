"""
test_intake.py: grades the Intake Agent on all 20 test pings and prints a scorecard.

Run from the project folder:
    python3 -m evals.test_intake

How each check is marked (see data/README.md for the columns):
  Team      If expected_team is a real team, the FINAL ticket must have that team.
            If it is NEEDS_INTAKE, the agent must NOT pick a team from the first message
            (it should ask instead of guessing).
  Priority  Same idea, with expected_priority.
  Speed     The agent's first reply must take less than 60 seconds.

Holdout set (evals/holdout_pings.csv)
  10 extra pings the rules were NOT written against. Each is graded on the agent's FIRST reply only
  (there are no scripted follow-ups): a real team/priority must already be decided, NEEDS_INTAKE
  means the agent must ask. The holdout score is REPORTED but does not fail the test run, because
  "fixing" misses by tuning rules to these messages would make them no longer unseen.

Uses only Python's built-in "unittest" library.
"""

import csv
import re
import unittest
from pathlib import Path

from src import config
from src.agents.intake_agent import IntakeAgent
from src.run_intake import load_followups, load_pings, run_conversation

PROJECT_ROOT = Path(__file__).resolve().parent.parent
NEEDS_INTAKE = "NEEDS_INTAKE"
HOLDOUT_FILE = PROJECT_ROOT / "evals" / "holdout_pings.csv"


def check(expected, first_turn_value, final_value):
    """Returns (is_correct, what the agent actually did) for the team or priority."""
    if expected == NEEDS_INTAKE:
        if first_turn_value is None:
            return True, "asked first"
        return False, f"guessed {first_turn_value} without asking"
    return final_value == expected, final_value if final_value is not None else "asked instead"


def grade(ping, result):
    ticket = result["ticket"] or {}
    team_ok, team_got = check(ping["expected_team"], result["first_turn"]["team"],
                              ticket.get("assignment_group"))
    priority_ok, priority_got = check(ping["expected_priority"], result["first_turn"]["priority"],
                                      ticket.get("priority"))
    fast = result["first_reply_seconds"] < config.FIRST_RESPONSE_TARGET_SECONDS
    return {"team_ok": team_ok, "team_got": team_got, "priority_ok": priority_ok,
            "priority_got": priority_got, "fast": fast}


def load_holdout():
    with open(HOLDOUT_FILE, newline="", encoding="utf-8") as f:
        return {row["ping_id"]: row for row in csv.DictReader(f)}


def grade_holdout(ping):
    """Send one unseen message and grade the agent's FIRST reply only."""
    agent = IntakeAgent(profile={"name": "Holdout User", "site": "Leeds, UK"})
    agent.handle(ping["message"])
    first_turn = agent.snapshot()
    # With no follow-ups, the "final" answer is what the agent decided after the first message.
    result = {"ticket": {"assignment_group": first_turn["team"], "priority": first_turn["priority"]},
              "first_turn": first_turn, "first_reply_seconds": agent.first_reply_seconds}
    return grade(ping, result)


class TestIntakeAgent(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        """Play all 20 conversations once; every test below checks the results."""
        cls.pings = load_pings()
        followups = load_followups()
        cls.results = {pid: run_conversation(ping, followups) for pid, ping in cls.pings.items()}
        cls.grades = {pid: grade(cls.pings[pid], cls.results[pid]) for pid in cls.pings}
        cls.holdout = load_holdout()
        cls.holdout_grades = {pid: grade_holdout(ping) for pid, ping in cls.holdout.items()}

    def test_team(self):
        for pid, g in self.grades.items():
            with self.subTest(ping=pid):
                self.assertTrue(g["team_ok"], f"expected {self.pings[pid]['expected_team']}, got {g['team_got']}")

    def test_priority(self):
        for pid, g in self.grades.items():
            with self.subTest(ping=pid):
                self.assertTrue(g["priority_ok"],
                                f"expected {self.pings[pid]['expected_priority']}, got {g['priority_got']}")

    def test_first_reply_under_60_seconds(self):
        for pid, g in self.grades.items():
            with self.subTest(ping=pid):
                self.assertTrue(g["fast"])

    def test_holdout_first_reply_under_60_seconds(self):
        """Holdout: only speed is enforced. Team and priority are reported in the scorecard."""
        self.assertEqual(len(self.holdout_grades), 10)
        for pid, g in self.holdout_grades.items():
            with self.subTest(ping=pid):
                self.assertTrue(g["fast"])

    def test_every_conversation_ends_with_a_ticket(self):
        for pid, result in self.results.items():
            with self.subTest(ping=pid):
                ticket = result["ticket"]
                self.assertIsNotNone(ticket, "conversation never finished")
                self.assertRegex(ticket["number"], r"^INC\d{7}$")
                self.assertEqual(ticket["state"], "New - unassigned")

    def test_no_test_answers_hard_coded_in_the_agent(self):
        """Honesty check: the agent's code must not mention any test or holdout ping ID."""
        agent_code = list((PROJECT_ROOT / "src" / "agents").glob("*.py"))
        for path in agent_code + [PROJECT_ROOT / "src" / "config.py", PROJECT_ROOT / "src" / "desk.py"]:
            with self.subTest(file=path.name):
                self.assertIsNone(re.search(r"(?:PING|HOLD)\d", path.read_text(encoding="utf-8")),
                                  f"{path.name} mentions a test ping ID")

    @classmethod
    def tearDownClass(cls):
        total = len(cls.grades)
        team = sum(g["team_ok"] for g in cls.grades.values())
        priority = sum(g["priority_ok"] for g in cls.grades.values())
        fast = sum(g["fast"] for g in cls.grades.values())
        slowest = max(r["first_reply_seconds"] for r in cls.results.values()) * 1000

        print("\n\n" + "=" * 78)
        print("INTAKE AGENT SCORECARD (mock mode)")
        print("=" * 78)
        print(f"{'Ping':<9}{'Scenario':<20}{'Team':<34}{'Priority':<15}")
        for pid, g in cls.grades.items():
            team_cell = ("OK   " if g["team_ok"] else "MISS ") + str(g["team_got"])
            prio_cell = ("OK   " if g["priority_ok"] else "MISS ") + str(g["priority_got"])
            print(f"{pid:<9}{cls.pings[pid]['scenario']:<20}{team_cell[:33]:<34}{prio_cell}")
        print("-" * 78)
        print(f"Team correct {team}/{total}, Priority correct {priority}/{total}, "
              f"First reply under 60s {fast}/{total}")
        h = cls.holdout_grades
        h_total = len(h)
        h_team = sum(g["team_ok"] for g in h.values())
        h_priority = sum(g["priority_ok"] for g in h.values())
        h_fast = sum(g["fast"] for g in h.values())
        print(f"Holdout (unseen, first reply only): Team correct {h_team}/{h_total}, "
              f"Priority correct {h_priority}/{h_total}, First reply under 60s {h_fast}/{h_total}")
        for pid, g in h.items():
            if not (g["team_ok"] and g["priority_ok"]):
                ping = cls.holdout[pid]
                print(f"  {pid} '{ping['message'][:45]}...': expected {ping['expected_team']} / "
                      f"{ping['expected_priority']}, got {g['team_got']} / {g['priority_got']}")
        print(f"(Slowest first reply: {slowest:.2f} milliseconds)")
        print("=" * 78)


if __name__ == "__main__":
    unittest.main(verbosity=2)
