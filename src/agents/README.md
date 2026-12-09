# src/agents/

The "agents": small Python programs that each do one job on the dispatch desk.

| Agent | Status | What it does |
|---|---|---|
| `intake_agent.py` | ✅ Built (session 2) | Replies instantly and asks only for missing details (name, site, application, issue, impact, urgency). It routes to a resolver team using `data/knowledge_base.csv` and **asks instead of guessing** when unsure. It sets P1–P4 and produces a draft ticket ("New - unassigned"). |
| Assignment agent | Session 3 | Checks `data/roster.csv` for who is on shift now and assigns round-robin (new tickets go to the incoming shift during handover). |
| Fallback agent | Session 3 | No acknowledgement in 3 minutes: alerts the human dispatcher. 5 minutes after that: alerts the shift team lead. |

Everything runs in **mock mode** (simple rules, no AI calls) set by `MODE` in `src/config.py`.
The language parts of the intake agent live in one class, `MockBrain`. A later `ClaudeBrain` with the
same methods can replace it without changing anything else.

Try it: `python3 -m src.run_intake PING006`
