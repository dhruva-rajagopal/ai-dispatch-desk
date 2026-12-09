"""
run_intake.py: play one test ping through the Intake Agent and print the conversation.

Run from the project folder:
    python3 -m src.run_intake              # list all test pings
    python3 -m src.run_intake PING006      # play one conversation
    python3 -m src.run_intake all          # play all 20
    python3 -m src.run_intake PING001 --no-profile   # pretend the chat profile is empty,
                                                       # so the agent also asks name and site

Who answers the agent's questions? A "pretend user":
  - name and site come from data/test_pings.csv (the user knows who and where they are)
  - everything else comes from data/followups.csv
  - if the agent asks something that isn't scripted, the pretend user says "I'm not sure, sorry."
"""

import csv
import json
import sys
import textwrap
from pathlib import Path

from src import config
from src.agents.intake_agent import IntakeAgent

DATA_FOLDER = Path(__file__).resolve().parent.parent / "data"
UNSURE_REPLY = "I'm not sure, sorry."
MAX_TURNS = 12   # safety limit so a conversation can never run forever


def load_pings():
    """All rows of test_pings.csv, as a dict: ping_id -> row."""
    with open(DATA_FOLDER / "test_pings.csv", newline="", encoding="utf-8") as f:
        return {row["ping_id"]: row for row in csv.DictReader(f)}


def load_followups():
    """All rows of followups.csv, as a dict: (ping_id, asked_field) -> user_reply."""
    with open(DATA_FOLDER / "followups.csv", newline="", encoding="utf-8") as f:
        return {(row["ping_id"], row["asked_field"]): row["user_reply"] for row in csv.DictReader(f)}


def pretend_user_reply(ping, field, followups):
    """What the pretend user says when the agent asks about `field`."""
    if field == "name":
        return ping["sender_name"]
    if field == "site":
        return ping["site_country"]
    return followups.get((ping["ping_id"], field), UNSURE_REPLY)


def run_conversation(ping, followups, use_profile=True):
    """
    Play a full conversation for one ping. Returns a dict with:
      agent                the IntakeAgent (holds the transcript and the ticket)
      first_turn           what the agent had decided after the FIRST message (team, priority)
      first_reply_seconds  how long the first reply took
    """
    profile = {"name": ping["sender_name"], "site": ping["site_country"]} if use_profile else {}
    agent = IntakeAgent(profile=profile, opened_at=ping["sent_at_ist"])

    agent.handle(ping["message"])
    first_turn = agent.snapshot()

    turns = 0
    while not agent.finished and turns < MAX_TURNS:
        agent.handle(pretend_user_reply(ping, agent.awaiting, followups))
        turns += 1

    return {"agent": agent, "ticket": agent.ticket, "first_turn": first_turn,
            "first_reply_seconds": agent.first_reply_seconds}


def print_conversation(ping, result):
    agent = result["agent"]
    print("=" * 90)
    print(f"{ping['ping_id']}  |  {ping['sent_at_ist']} IST  |  {ping['sender_name']} ({ping['site_country']})")
    print(f"Scenario: {ping['scenario']}   |   Mode: {config.MODE}")
    print("=" * 90)
    for line in agent.transcript:
        label = "USER  > " if line["from"] == "user" else "AGENT > "
        print(textwrap.fill(line["text"], width=90, initial_indent=label, subsequent_indent=" " * 8))
        print()
    ms = result["first_reply_seconds"] * 1000
    print(f"First reply took {ms:.2f} milliseconds (target: under {config.FIRST_RESPONSE_TARGET_SECONDS} seconds)")
    print()
    if agent.ticket:
        print("--- Draft ticket (JSON) ---")
        ticket = dict(agent.ticket)
        ticket.pop("chat_transcript")   # already printed above
        print(json.dumps(ticket, indent=2))
    else:
        print("No ticket: the conversation did not finish.")
    print()


def main():
    args = sys.argv[1:]
    use_profile = "--no-profile" not in args
    args = [a for a in args if a != "--no-profile"]

    pings = load_pings()
    if not args:
        print("Usage: python3 -m src.run_intake PING006   (or 'all')\n")
        for ping in pings.values():
            print(f"  {ping['ping_id']}  {ping['scenario']:<20} {ping['message'][:60]}")
        return

    wanted = list(pings) if args[0].lower() == "all" else [args[0].upper()]
    followups = load_followups()
    for ping_id in wanted:
        if ping_id not in pings:
            print(f"Unknown ping '{ping_id}'. Run without arguments to see the list.")
            return
        print_conversation(pings[ping_id], run_conversation(pings[ping_id], followups, use_profile))


if __name__ == "__main__":
    main()
