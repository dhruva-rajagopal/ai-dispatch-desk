"""
desk.py: runs the whole dispatch desk for one chat ping, on a simulated clock.

The flow, and who does what:
  1. Intake Agent    chats with the user until the ticket is ready (questions answered by the
                     "pretend user" from data/followups.csv, each reply 30 simulated seconds later)
  2. Intake Agent -> Roster Agent:   "please assign this ticket"
     Roster Agent -> Intake Agent:   "assigned to <engineer>, here's why"
  3. Roster Agent -> engineer:       "you've been assigned, please acknowledge"
     Intake Agent -> user:           "<engineer> has your ticket"
  4. Fallback Agent watches the clock: engineer acknowledges, or dispatcher (+3 min),
                                       then team lead (+8 min) are alerted.

Everything said is recorded as a message on one TIMELINE, so a reviewer can see the agents
collaborating. Nothing really waits: the clock is moved forward by the configured amounts.
"""

import time
from datetime import datetime, timedelta

from src import config
from src.agents.fallback_agent import FallbackAgent
from src.agents.intake_agent import IntakeAgent
from src.agents.messages import make_message
from src.run_intake import MAX_TURNS, pretend_user_reply


def parse_time(text):
    return datetime.strptime(text, "%Y-%m-%d %H:%M")


def run_ping(ping, followups, roster_agent, fallback_agent=None, use_profile=True):
    """
    Run one ping end to end. Pass the SAME roster_agent for every ping in a day, so the
    round-robin remembers who already got tickets.

    Returns a dict: timeline, ticket, first_turn, first_reply_seconds, assignment, sent_at.
    """
    fallback_agent = fallback_agent or FallbackAgent()
    sent_at = parse_time(ping["sent_at_ist"])
    user = ping["sender_name"]
    profile = {"name": ping["sender_name"], "site": ping["site_country"]} if use_profile else {}
    intake = IntakeAgent(profile=profile, opened_at=ping["sent_at_ist"])

    timeline = []
    clock = sent_at
    first_turn = None
    message = ping["message"]

    # --- 1. The chat ---------------------------------------------------------------
    for _ in range(MAX_TURNS + 1):
        timeline.append(make_message(clock, user, "Intake Agent", "chat", message))
        started = time.perf_counter()
        reply = intake.handle(message)
        clock += timedelta(seconds=time.perf_counter() - started)   # the agent's real thinking time
        timeline.append(make_message(clock, "Intake Agent", user, "chat", reply))
        if first_turn is None:
            first_turn = intake.snapshot()
        if intake.finished:
            break
        clock += timedelta(seconds=config.SIMULATED_USER_REPLY_SECONDS)
        message = pretend_user_reply(ping, intake.awaiting, followups)

    ticket = intake.ticket
    result = {"ping": ping, "sent_at": sent_at, "timeline": timeline, "ticket": ticket,
              "first_turn": first_turn, "first_reply_seconds": intake.first_reply_seconds,
              "assignment": None}
    if ticket is None:
        return result

    # --- 2. Agent-to-agent hand-off --------------------------------------------------
    request = intake.assignment_request(clock)
    roster_reply = roster_agent.handle(request)
    timeline += [request, roster_reply]
    assignment = roster_reply["data"]
    result["assignment"] = assignment

    # --- 3. Tell the engineer and the user ----------------------------------------
    user_update = intake.record_assignment(roster_reply, clock)
    if assignment["status"] == "assigned":
        engineer = assignment["engineer"]
        timeline.append(make_message(clock, "Roster Agent", f"{engineer['name']} (Engineer)", "alert",
                                     f"You've been assigned {ticket['number']} ({ticket['priority']}): "
                                     f"\"{ticket['short_description']}\" Please acknowledge."))
    if user_update:
        timeline.append(make_message(clock, "Intake Agent", user, "chat", user_update))

    # --- 4. The fallback ladder ----------------------------------------------------
    acknowledges = ping.get("engineer_acknowledges", "yes").strip().lower() == "yes"
    acknowledged_at = clock + timedelta(seconds=config.SIMULATED_ENGINEER_ACK_SECONDS) if acknowledges else None
    timeline += fallback_agent.watch(ticket, assignment, clock, acknowledged_at)

    timeline.sort(key=lambda m: m["time"])   # keep strict time order (sort is stable)
    return result
