"""
messages.py: the one format every agent uses to talk: to each other, and to people.

A message is a plain Python dict, so it is easy to print on a timeline, save as JSON,
or (in a future live mode) show to Claude:

    {"time": <when it was sent>, "from": "Intake Agent", "to": "Roster Agent",
     "kind": "agent", "text": "Please assign INC0010009 ...", "data": {...details...}}

kind is one of:
    "chat"   a chat message between the user and the Intake Agent
    "agent"  one agent talking to another agent
    "alert"  an agent notifying a person (engineer, dispatcher, team lead)
    "ack"    a person acknowledging a ticket
"""

KIND_LABELS = {"chat": "CHAT", "agent": "AGENT", "alert": "ALERT", "ack": "ACK"}


def make_message(when, sender, recipient, kind, text, data=None):
    """Build one message. `text` is for humans to read; `data` is for the receiving agent."""
    return {"time": when, "from": sender, "to": recipient, "kind": kind, "text": text,
            "data": data or {}}
