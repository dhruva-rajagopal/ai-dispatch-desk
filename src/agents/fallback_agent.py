"""
fallback_agent.py: the Fallback Agent. It makes sure no ticket is left unacknowledged.

The fallback ladder (see docs/adr/0003-human-fallback-ladder.md), timed from assignment:
    Engineer acknowledges within 3 minutes      -> ticket "In progress". Done.
    No acknowledgement after 3 minutes          -> alert the shift DISPATCHER: "please take it from here"
    Still none 5 minutes after that (8 in all)  -> alert the shift TEAM LEAD

It runs on a SIMULATED clock: instead of really waiting, it is told when (or whether) the
engineer acknowledges and works out what would have happened, minute by minute.

This agent is plain Python in every mode: escalation timing must be exact and auditable.
"""

from datetime import timedelta

from src import config
from src.agents.messages import make_message

AGENT_NAME = "Fallback Agent"

STATE_IN_PROGRESS = "In progress"
STATE_DISPATCHER_ALERTED = "Escalated - dispatcher alerted"
STATE_TEAM_LEAD_ALERTED = "Escalated - team lead alerted"

TIME_FORMAT = "%Y-%m-%d %H:%M:%S"


class FallbackAgent:

    def watch(self, ticket, assignment, assigned_at, acknowledged_at):
        """
        Walk the ladder for one ticket and return the timeline messages it produces.

        ticket           the ticket dict (its state, escalations and work notes are updated here)
        assignment       the Roster Agent's reply data (engineer, dispatcher, team lead)
        assigned_at      when the ticket was assigned
        acknowledged_at  when the engineer acknowledges, or None if nobody ever does
        """
        if assignment.get("status") != "assigned":
            return []   # no engineer was assigned (e.g. the dispatcher already owns it): nothing to watch

        engineer = assignment["engineer"]
        dispatcher = assignment["dispatcher"]
        team_lead = assignment["team_lead"]
        number = ticket["number"]
        summary = f"{number} ({ticket['assignment_group']}, {ticket['priority']})"

        dispatcher_due = assigned_at + timedelta(minutes=config.ACK_TIMEOUT_MINUTES)
        team_lead_due = dispatcher_due + timedelta(minutes=config.TEAM_LEAD_EXTRA_MINUTES)
        ticket.setdefault("escalations", [])
        events = []

        def acknowledged_by(deadline):
            return acknowledged_at is not None and acknowledged_at <= deadline

        def record_acknowledgement():
            minutes = (acknowledged_at - assigned_at).total_seconds() / 60
            ticket["state"] = STATE_IN_PROGRESS
            ticket["acknowledged_at"] = acknowledged_at.strftime(TIME_FORMAT)
            ticket["work_notes"].append(f"Acknowledged by {engineer['name']} {minutes:.1f} minutes after "
                                        f"assignment. State: {STATE_IN_PROGRESS}.")
            events.append(make_message(acknowledged_at, engineer["name"], AGENT_NAME, "ack",
                                       f"Acknowledged {number}. I'm on it."))

        # Step 1: did the engineer acknowledge within 3 minutes?
        if acknowledged_by(dispatcher_due):
            record_acknowledgement()
            return events

        # Step 2: alert the shift dispatcher.
        ticket["state"] = STATE_DISPATCHER_ALERTED
        ticket["escalations"].append({"level": "Dispatcher", "name": dispatcher["name"],
                                      "at": dispatcher_due.strftime(TIME_FORMAT)})
        ticket["work_notes"].append(f"No acknowledgement from {engineer['name']} after "
                                    f"{config.ACK_TIMEOUT_MINUTES} minutes: dispatcher "
                                    f"{dispatcher['name']} alerted.")
        events.append(make_message(
            dispatcher_due, AGENT_NAME, f"{dispatcher['name']} (Dispatcher)", "alert",
            f"{summary} was assigned to {engineer['name']} at {assigned_at:%H:%M} but has not been "
            f"acknowledged for {config.ACK_TIMEOUT_MINUTES} minutes. Please take it from here."))

        if acknowledged_by(team_lead_due):
            record_acknowledgement()
            return events

        # Step 3: alert the shift team lead.
        total = config.ACK_TIMEOUT_MINUTES + config.TEAM_LEAD_EXTRA_MINUTES
        ticket["state"] = STATE_TEAM_LEAD_ALERTED
        ticket["escalations"].append({"level": "Shift Team Lead", "name": team_lead["name"],
                                      "at": team_lead_due.strftime(TIME_FORMAT)})
        ticket["work_notes"].append(f"Still no acknowledgement {total} minutes after assignment: "
                                    f"shift team lead {team_lead['name']} alerted.")
        events.append(make_message(
            team_lead_due, AGENT_NAME, f"{team_lead['name']} (Shift Team Lead)", "alert",
            f"{summary} is still unacknowledged {total} minutes after assignment. Dispatcher "
            f"{dispatcher['name']} was alerted at {dispatcher_due:%H:%M}. Please step in."))
        return events
