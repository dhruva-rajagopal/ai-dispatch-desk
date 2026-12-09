"""
test_assignment.py: grades the Roster Agent, the agent hand-off and the fallback ladder.

Run from the project folder:
    python3 -m evals.test_assignment

What it checks:
  1. Every ticket is assigned to an ENGINEER of the RIGHT TEAM who is ON SHIFT at that moment.
     "On shift" is checked straight against data/roster.csv with this file's OWN time arithmetic,
     not the Roster Agent's code, so a bug in the agent can't mark its own homework.
  2. Handover pings go to the INCOMING shift (the one that started under 30 minutes earlier).
  3. The fallback ladder: acknowledged tickets are "In progress" with no escalation; unacknowledged
     ones alert the shift dispatcher at +3 min and the shift team lead at +8 min.
     PING009 specifically: dispatcher at 02:18, team lead at 02:23 (Night shift of 17 Dec).
  4. Round-robin is fair: 7 tickets to one team in one shift split 3/2/2 in strict rotation,
     and a new shift starts its own rotation.
  5. Shift boundaries (05:59, 06:00, 13:59, 14:00, 23:59, after midnight) and a date outside the roster.

Uses only Python's built-in "unittest" library.
"""

import csv
import unittest
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

from src import config
from src.agents.roster_agent import RosterAgent
from src.desk import run_ping
from src.run_intake import load_followups, load_pings

PROJECT_ROOT = Path(__file__).resolve().parent.parent
TIME_FORMAT = "%Y-%m-%d %H:%M:%S"


# ---- independent helpers (deliberately NOT using the Roster Agent's code) ------------------
def load_roster_rows():
    with open(PROJECT_ROOT / "data" / "roster.csv", newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def shift_window(row):
    """(start, end) of a roster row, using the nominal 8-hour shift."""
    start = datetime.strptime(f"{row['date']} {row['shift_start_ist']}", "%Y-%m-%d %H:%M")
    return start, start + timedelta(hours=config.SHIFT_LENGTH_HOURS)


def rows_covering(roster_rows, person_id, when):
    """Roster rows where this person's shift has started and not yet (nominally) ended at `when`."""
    return [r for r in roster_rows if r["person_id"] == person_id
            and shift_window(r)[0] <= when < shift_window(r)[1]]


def minutes_into_shift(run, roster_rows):
    """How many minutes after its shift started was this ticket assigned? None if not on shift."""
    t = run["ticket"]
    assigned_at = datetime.strptime(t["assigned_at"], TIME_FORMAT)
    rows = rows_covering(roster_rows, t.get("assigned_to_id"), assigned_at)
    if not rows:
        return None
    return (assigned_at - shift_window(rows[0])[0]).total_seconds() / 60


def went_to_incoming_shift(run, roster_rows):
    minutes = minutes_into_shift(run, roster_rows)
    return minutes is not None and minutes < config.HANDOVER_OVERLAP_MINUTES


def is_correct_assignment(ping, run, roster_rows):
    """Returns (ok, explanation)."""
    t = run["ticket"]
    if not t or not t.get("assigned_to_id"):
        return False, "not assigned"
    assigned_at = datetime.strptime(t["assigned_at"], TIME_FORMAT)
    rows = rows_covering(roster_rows, t["assigned_to_id"], assigned_at)
    if not rows:
        return False, f"{t['assigned_to']} is not on shift at {assigned_at:%H:%M}"
    row = rows[0]
    if row["role"] != "Engineer":
        return False, f"{t['assigned_to']} is a {row['role']}, not an engineer"
    if row["team"] != t["assignment_group"]:
        return False, f"{t['assigned_to']} is in {row['team']}, ticket is for {t['assignment_group']}"
    expected = ping["expected_team"]
    if expected != "NEEDS_INTAKE" and row["team"] != expected:
        return False, f"team {row['team']}, expected {expected}"
    return True, f"{t['assigned_to']} ({row['team']}, {row['shift']} {row['date'][5:]})"


def is_correct_ladder(ping, run):
    """Returns (ok, explanation) for the fallback ladder outcome."""
    t = run["ticket"]
    escalations = t.get("escalations", [])
    if ping["engineer_acknowledges"] == "yes":
        ok = t["state"] == "In progress" and not escalations
        return ok, "In progress" if ok else f"state {t['state']}, escalations {escalations}"
    assigned_at = datetime.strptime(t["assigned_at"], TIME_FORMAT)
    expected = [("Dispatcher", assigned_at + timedelta(minutes=config.ACK_TIMEOUT_MINUTES)),
                ("Shift Team Lead", assigned_at + timedelta(minutes=config.ACK_TIMEOUT_MINUTES
                                                            + config.TEAM_LEAD_EXTRA_MINUTES))]
    got = [(e["level"], datetime.strptime(e["at"], TIME_FORMAT)) for e in escalations]
    ok = [(lvl, at.strftime("%H:%M")) for lvl, at in got] == [(lvl, at.strftime("%H:%M")) for lvl, at in expected]
    return ok, " -> ".join(f"{lvl} {at:%H:%M}" for lvl, at in got) or "no escalation"


def round_robin_check():
    """7 Network tickets in one Morning shift, then 1 in the Afternoon. Returns (ok, explanation)."""
    roster = RosterAgent()
    when = datetime(2026, 12, 16, 10, 0)
    on_shift = roster.who_is_on_shift("Network", when)
    picks = [roster.next_engineer("Network", on_shift)[0]["name"] for _ in range(7)]
    engineers = [e["name"] for e in on_shift["engineers"]]
    strict_rotation = picks == [engineers[i % len(engineers)] for i in range(7)]
    counts = sorted(Counter(picks).values())
    afternoon = roster.who_is_on_shift("Network", datetime(2026, 12, 16, 15, 0))
    fresh = roster.next_engineer("Network", afternoon)[0]["name"] == afternoon["engineers"][0]["name"]
    ok = strict_rotation and counts == [2, 2, 3] and fresh
    return ok, f"7 tickets split {counts}; strict rotation: {strict_rotation}; new shift starts fresh: {fresh}"


BOUNDARY_CASES = [
    # (time, expected shift name, expected shift date)
    ("2026-12-18 02:15", "Night", "2026-12-17"),
    ("2026-12-17 23:59", "Night", "2026-12-17"),
    ("2026-12-16 05:59", "Night", "2026-12-15"),
    ("2026-12-16 06:00", "Morning", "2026-12-16"),
    ("2026-12-16 13:59", "Morning", "2026-12-16"),
    ("2026-12-16 14:00", "Afternoon", "2026-12-16"),
    ("2026-12-16 22:00", "Night", "2026-12-16"),
    ("2026-12-28 05:30", "Night", "2026-12-27"),   # last night of the roster, after midnight
]


def boundary_results():
    roster = RosterAgent()
    results = []
    for when_text, shift, date in BOUNDARY_CASES:
        got = roster.who_is_on_shift("Linux", datetime.strptime(when_text, "%Y-%m-%d %H:%M"))
        got_label = f"{got['shift_name']} {got['shift_date']}" if got else "nothing"
        results.append((when_text, f"{shift} {date}", got_label, got_label == f"{shift} {date}"))
    return results


# ---- the tests -------------------------------------------------------------------------------
class TestAssignment(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        """Run all 20 pings in time order through ONE roster, like a real fortnight."""
        cls.roster_rows = load_roster_rows()
        cls.pings = load_pings()
        followups = load_followups()
        roster = RosterAgent()
        ordered = sorted(cls.pings, key=lambda pid: cls.pings[pid]["sent_at_ist"])
        cls.runs = {pid: run_ping(cls.pings[pid], followups, roster) for pid in ordered}
        cls.assignment = {pid: is_correct_assignment(cls.pings[pid], r, cls.roster_rows) for pid, r in cls.runs.items()}
        cls.ladder = {pid: is_correct_ladder(cls.pings[pid], r) for pid, r in cls.runs.items()}
        cls.handover_ids = [pid for pid in ordered if cls.pings[pid]["scenario"] == "handover"]
        cls.round_robin = round_robin_check()
        cls.boundaries = boundary_results()

    def test_assigned_engineer_is_on_shift_in_right_team(self):
        for pid, (ok, why) in self.assignment.items():
            with self.subTest(ping=pid):
                self.assertTrue(ok, why)

    def test_handover_pings_go_to_incoming_shift(self):
        self.assertEqual(len(self.handover_ids), 2)
        for pid in self.handover_ids:
            with self.subTest(ping=pid):
                self.assertTrue(went_to_incoming_shift(self.runs[pid], self.roster_rows),
                                "should be the shift that has only just started (incoming)")

    def test_fallback_ladder_for_every_ping(self):
        for pid, (ok, why) in self.ladder.items():
            with self.subTest(ping=pid):
                self.assertTrue(ok, why)

    def test_ping009_alerts_dispatcher_0218_and_team_lead_0223(self):
        t = self.runs["PING009"]["ticket"]
        night_17 = [r for r in self.roster_rows if r["date"] == "2026-12-17" and r["shift"] == "Night"]
        dispatcher = next(r["name"] for r in night_17 if r["role"] == "Dispatcher")
        lead = next(r["name"] for r in night_17 if r["role"] == "Shift Team Lead")
        self.assertEqual([(e["level"], e["name"], e["at"][11:16]) for e in t["escalations"]],
                         [("Dispatcher", dispatcher, "02:18"), ("Shift Team Lead", lead, "02:23")])
        self.assertEqual(t["state"], "Escalated - team lead alerted")

    def test_agents_talk_to_each_other(self):
        """Every ticket shows an Intake -> Roster request and a Roster -> Intake reply on the timeline."""
        for pid, run in self.runs.items():
            with self.subTest(ping=pid):
                pairs = [(m["from"], m["to"]) for m in run["timeline"] if m["kind"] == "agent"]
                self.assertIn(("Intake Agent", "Roster Agent"), pairs)
                self.assertIn(("Roster Agent", "Intake Agent"), pairs)

    def test_round_robin_is_fair(self):
        ok, why = self.round_robin
        self.assertTrue(ok, why)

    def test_shift_boundaries(self):
        for when_text, expected, got, ok in self.boundaries:
            with self.subTest(time=when_text):
                self.assertTrue(ok, f"expected {expected}, got {got}")

    def test_time_outside_roster_goes_to_a_human(self):
        roster = RosterAgent()
        self.assertIsNone(roster.who_is_on_shift("Linux", datetime(2027, 1, 5, 10, 0)))
        reply = roster.handle({"from": "Intake Agent", "data": {
            "request": "assign_ticket", "ticket_number": "INC0000000", "team": "Linux",
            "when": datetime(2027, 1, 5, 10, 0)}})
        self.assertEqual(reply["data"]["status"], "no_roster")

    @classmethod
    def tearDownClass(cls):
        n = len(cls.runs)
        assigned_ok = sum(ok for ok, _ in cls.assignment.values())
        ladder_ok = sum(ok for ok, _ in cls.ladder.values())
        handover_ok = sum(went_to_incoming_shift(cls.runs[p], cls.roster_rows) for p in cls.handover_ids)
        p9 = cls.runs["PING009"]["ticket"].get("escalations", [])
        p9_text = ", ".join(f"{e['level']} {e['name']} at {e['at'][11:16]}" for e in p9) or "no escalation"
        boundary_ok = sum(ok for *_, ok in cls.boundaries)

        print("\n\n" + "=" * 100)
        print("ASSIGNMENT & FALLBACK SCORECARD (mock mode, simulated clock)")
        print("=" * 100)
        print(f"{'Ping':<9}{'Assigned to (team, shift)':<62}{'Ladder'}")
        for pid in cls.runs:
            a_ok, a_why = cls.assignment[pid]
            l_ok, l_why = cls.ladder[pid]
            print(f"{pid:<9}{(('OK   ' if a_ok else 'MISS ') + a_why)[:60]:<62}{('OK   ' if l_ok else 'MISS ') + l_why}")
        print("-" * 100)
        print(f"Assigned to an on-shift engineer of the right team: {assigned_ok}/{n}")
        print(f"Handover pings sent to the incoming shift:          {handover_ok}/{len(cls.handover_ids)}")
        print(f"Fallback ladder correct:                            {ladder_ok}/{n}")
        print(f"PING009 ladder: {p9_text}  (expected 02:18 and 02:23)")
        print(f"Round-robin fair: {'yes' if cls.round_robin[0] else 'NO'} ({cls.round_robin[1]})")
        print(f"Shift boundary checks:                              {boundary_ok}/{len(cls.boundaries)}")
        print("=" * 100)


if __name__ == "__main__":
    unittest.main(verbosity=2)
