# src/agents/

The "agents": small Python programs that each do one job on the dispatch desk. They talk to each other
using one simple message format (`messages.py`), and every message appears on the desk's timeline.

| Agent | File | What it does |
|---|---|---|
| **Intake Agent** | `intake_agent.py` | Replies instantly and asks only for missing details. It routes to a resolver team using `data/knowledge_base.csv`, asks instead of guessing when unsure, sets P1–P4 and creates the ticket. It then asks the Roster Agent to assign the ticket and tells the user who has it. |
| **Roster Agent** | `roster_agent.py` | Answers "who is on shift for team X at time T?" from `data/roster.csv`. It handles the handover (new tickets go to the incoming shift) and night shifts that cross midnight, and assigns round-robin within each shift. |
| **Fallback Agent** | `fallback_agent.py` | Watches for acknowledgement. No ack in 3 min: alerts the shift dispatcher. 5 min after that: alerts the shift team lead. |
| *(message format)* | `messages.py` | The single dict format every agent uses: time, from, to, kind (chat/agent/alert/ack), text, data. |

`src/desk.py` (one level up) wires them together for one ping on a simulated clock.

Only the intake agent's **language** parts (in `MockBrain`) will change in live mode. Routing, rosters,
round-robin and the fallback ladder stay plain Python, because they must be exact and auditable.

Try it: `python3 -m src.run_desk PING009`
