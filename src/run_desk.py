"""
run_desk.py: run one ping through the whole desk and print a timeline.

Run from the project folder:
    python3 -m src.run_desk              # list the test pings
    python3 -m src.run_desk PING009      # one ping, end to end
    python3 -m src.run_desk all          # all 20, in time order, sharing one roster (round-robin carries over)

Timeline labels:
    CHAT   user <-> Intake Agent          AGENT  agent <-> agent
    ALERT  agent -> a person              ACK    a person acknowledges the ticket
"""

import json
import sys
import textwrap

from src import config
from src.agents.messages import KIND_LABELS
from src.agents.roster_agent import RosterAgent
from src.desk import run_ping
from src.run_intake import load_followups, load_pings


def print_timeline(result):
    ping = result["ping"]
    print("=" * 96)
    print(f"{ping['ping_id']}  |  {ping['sender_name']} ({ping['site_country']})  |  scenario: {ping['scenario']}"
          f"  |  engineer acknowledges: {ping['engineer_acknowledges']}  |  mode: {config.MODE}")
    print("=" * 96)
    current_day = None
    for m in result["timeline"]:
        day = m["time"].strftime("%a %d %b %Y")
        if day != current_day:
            print(f"--- {day} (IST) ---")
            current_day = day
        head = f"{m['time']:%H:%M:%S}  {KIND_LABELS[m['kind']]:<5}  {m['from']} -> {m['to']}: "
        print(textwrap.fill(m["text"], width=96, initial_indent=head, subsequent_indent=" " * 17))
    print()
    print(f"First reply: {result['first_reply_seconds']:.3f} seconds "
          f"(target under {config.FIRST_RESPONSE_TARGET_SECONDS} s)")
    ticket = result["ticket"]
    if ticket:
        print("\n--- Final ticket (JSON) ---")
        shown = {k: v for k, v in ticket.items() if k != "chat_transcript"}
        print(json.dumps(shown, indent=2))
    print()


def main():
    args = sys.argv[1:]
    pings = load_pings()
    if not args:
        print("Usage: python3 -m src.run_desk PING009   (or 'all')\n")
        for p in pings.values():
            print(f"  {p['ping_id']}  {p['sent_at_ist']}  ack={p['engineer_acknowledges']:<3}  "
                  f"{p['scenario']:<19} {p['message'][:45]}")
        return

    if args[0].lower() == "all":
        wanted = sorted(pings, key=lambda pid: pings[pid]["sent_at_ist"])
    elif args[0].upper() in pings:
        wanted = [args[0].upper()]
    else:
        print(f"Unknown ping '{args[0]}'. Run without arguments to see the list.")
        return

    followups = load_followups()
    roster = RosterAgent()
    for ping_id in wanted:
        print_timeline(run_ping(pings[ping_id], followups, roster))


if __name__ == "__main__":
    main()
