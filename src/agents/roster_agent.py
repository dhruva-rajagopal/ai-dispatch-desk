"""
roster_agent.py: the Roster Agent. It knows who is on shift and assigns tickets fairly.

What it does, in plain English
------------------------------
1. Answers "who is on shift for team X at time T?" from data/roster.csv: the team's engineers,
   the shift team lead and the shift dispatcher.
2. Applies the shift rules:
   - A ticket belongs to the shift that started MOST RECENTLY. During the 30-minute handover
     (e.g. 14:00-14:30) that is the INCOMING shift. The outgoing shift is reported as backup.
   - Night shifts cross midnight and are dated by the day they START: 02:15 on 18 Dec belongs
     to the Night shift of 17 Dec.
3. Assigns round-robin: within each shift (one date + one shift + one team), tickets go to
   engineer 1, 2, 3, 1, 2, 3 ... so nobody on that shift gets more than one ticket ahead.
4. Talks to other agents with messages (see messages.py): it receives an "assign_ticket"
   request and replies with who got the ticket and why.

This agent is plain Python in every mode: shift rules must be exact, not "understood".
"""

import csv
from datetime import datetime, timedelta
from pathlib import Path

from src import config
from src.agents.messages import make_message

PROJECT_ROOT = Path(__file__).resolve().parents[2]
ROSTER_FILE = PROJECT_ROOT / "data" / "roster.csv"
AGENT_NAME = "Roster Agent"


def load_roster(path=ROSTER_FILE):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def incoming_shift(when):
    """
    Which shift owns a NEW ticket at time `when`? The one whose start time passed most recently.
    Returns (shift_date, shift_name, shift_start).

    How: try every shift start today and yesterday, keep those already started, pick the latest.
      18 Dec 02:15 -> candidates include Night of 17 Dec (started 17 Dec 22:00): the latest one.
      16 Dec 14:10 -> Afternoon of 16 Dec (started 14:00), not Morning (started 06:00).
    """
    candidates = []
    for days_back in (0, 1):
        day = when.date() - timedelta(days=days_back)
        for shift_name, start_text in config.SHIFTS:
            start = datetime.combine(day, datetime.strptime(start_text, "%H:%M").time())
            if start <= when:
                candidates.append((start, day, shift_name))
    start, day, shift_name = max(candidates)
    return day, shift_name, start


def person(row):
    """The parts of a roster row that describe a person."""
    return {"person_id": row["person_id"], "name": row["name"], "email": row["email"]}


class RosterAgent:

    def __init__(self, roster_rows=None):
        self.rows = roster_rows if roster_rows is not None else load_roster()
        # How many tickets each shift-team has received so far:
        # (shift_date, shift_name, team) -> count. This is the round-robin memory.
        self.tickets_given = {}

    # ---- question 1: who is on shift? --------------------------------------------
    def who_is_on_shift(self, team, when):
        """
        Returns a dict describing the shift that owns new tickets at `when`, or None if the
        roster has no rows for that shift (e.g. a date outside the 2 weeks we have).
        """
        shift_date, shift_name, shift_start = incoming_shift(when)
        rows = [r for r in self.rows if r["date"] == shift_date.isoformat() and r["shift"] == shift_name]
        if not rows:
            return None

        handover_ends = shift_start + timedelta(minutes=config.HANDOVER_OVERLAP_MINUTES)
        in_handover = when < handover_ends
        outgoing = None
        if in_handover:
            # The shift that was on just before this one is still around as backup.
            out_date, out_name, _ = incoming_shift(shift_start - timedelta(minutes=1))
            outgoing = {
                "shift_date": out_date, "shift_name": out_name, "until": handover_ends,
                "engineers": [person(r) for r in self.rows
                              if r["date"] == out_date.isoformat() and r["shift"] == out_name
                              and r["team"] == team and r["role"] == "Engineer"],
            }

        def first_with_role(role):
            matches = [person(r) for r in rows if r["role"] == role]
            return matches[0] if matches else None

        return {
            "shift_date": shift_date,
            "shift_name": shift_name,
            "shift_start": shift_start,
            "engineers": [person(r) for r in rows if r["team"] == team and r["role"] == "Engineer"],
            "team_lead": first_with_role("Shift Team Lead"),
            "dispatcher": first_with_role("Dispatcher"),
            "in_handover": in_handover,
            "outgoing_backup": outgoing,
        }

    # ---- question 2: who gets this ticket? ---------------------------------------
    def next_engineer(self, team, on_shift):
        """Round-robin: the engineer whose turn it is on this shift. Returns (engineer, turn number)."""
        key = (on_shift["shift_date"], on_shift["shift_name"], team)
        given_so_far = self.tickets_given.get(key, 0)
        engineers = on_shift["engineers"]
        engineer = engineers[given_so_far % len(engineers)]
        self.tickets_given[key] = given_so_far + 1
        return engineer, given_so_far + 1

    # ---- talking to other agents --------------------------------------------------
    def handle(self, request):
        """Answer a message from another agent. Supports request type 'assign_ticket'."""
        data = request["data"]
        when, team, number = data["when"], data["team"], data["ticket_number"]
        sender = request["from"]

        if data.get("request") != "assign_ticket":
            return make_message(when, AGENT_NAME, sender, "agent",
                                f"Sorry, I don't understand the request '{data.get('request')}'.",
                                {"status": "error"})

        on_shift = self.who_is_on_shift(team, when)
        if on_shift is None:
            return make_message(when, AGENT_NAME, sender, "agent",
                                f"I have no roster for {when:%Y-%m-%d %H:%M}. {number} needs a human "
                                "to assign it.", {"status": "no_roster", "ticket_number": number})

        shift_label = f"{on_shift['shift_name']} shift of {on_shift['shift_date']:%d %b %Y}"
        if not on_shift["engineers"]:
            # e.g. the intake agent could not pick a team: the shift dispatcher takes it.
            dispatcher = on_shift["dispatcher"]
            return make_message(when, AGENT_NAME, sender, "agent",
                                f"No '{team}' engineers on the roster, so {number} goes to the "
                                f"{shift_label} dispatcher, {dispatcher['name']}.",
                                {"status": "to_dispatcher", "ticket_number": number, "dispatcher": dispatcher,
                                 "team_lead": on_shift["team_lead"], "shift_date": on_shift["shift_date"],
                                 "shift_name": on_shift["shift_name"]})

        engineer, turn = self.next_engineer(team, on_shift)
        names = ", ".join(e["name"] for e in on_shift["engineers"])
        reason = (f"{shift_label} is on duty. {team} engineers on shift: {names}. "
                  f"Round-robin: this is ticket {turn} for {team} this shift, so it goes to {engineer['name']}.")
        if on_shift["in_handover"]:
            backup = on_shift["outgoing_backup"]
            reason += (f" Handover window: new tickets go to the incoming {on_shift['shift_name']} shift; "
                       f"the outgoing {backup['shift_name']} shift "
                       f"({', '.join(e['name'] for e in backup['engineers'])}) is backup until "
                       f"{backup['until']:%H:%M}.")

        text = (f"Assigned {number} to {engineer['name']} ({team}, {shift_label}). "
                f"Shift team lead: {on_shift['team_lead']['name']}. "
                f"Dispatcher: {on_shift['dispatcher']['name']}.")
        if on_shift["in_handover"]:
            text += " (Handover in progress: sent to the incoming shift.)"

        return make_message(when, AGENT_NAME, sender, "agent", text, {
            "status": "assigned", "ticket_number": number, "team": team,
            "engineer": engineer, "team_lead": on_shift["team_lead"], "dispatcher": on_shift["dispatcher"],
            "shift_date": on_shift["shift_date"], "shift_name": on_shift["shift_name"],
            "in_handover": on_shift["in_handover"], "reason": reason,
        })
