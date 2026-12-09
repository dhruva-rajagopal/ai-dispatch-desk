# evals/

"Evals" are automatic tests that grade the agent. They use only Python's built-in `unittest`.

## test_intake.py: grades the intake agent
Run from the project folder:
```
python3 -m evals.test_intake
```
It plays all 20 conversations in `data/test_pings.csv` to the end. When the agent asks a question,
the scripted replies in `data/followups.csv` answer it. Then it checks:

| Check | How it's marked |
|---|---|
| **Team** | If `expected_team` is a real team, the final ticket must have that team. If it is `NEEDS_INTAKE`, the agent must *ask* after the first message, not pick a team. |
| **Priority** | The same idea, with `expected_priority`. |
| **First reply under 60s** | Times the agent's first reply. |
| Every conversation ends with a ticket | Ticket ID looks like `INC0010001`, status is "New - unassigned". |
| Honesty | The agent's code must not mention any test ping ID (no hard-coded answers). |

It ends with a scorecard like: `Team correct 20/20, Priority correct 20/20, First reply under 60s 20/20`.

**A caveat:** the rules were written while looking at these 20 pings, so a high score here partly
reflects that. New wording will catch the mock rules out more often (see "Known mock-mode gaps" in
`CLAUDE.md`). Later sessions should add fresh, unseen pings to keep the score honest.

*Coming in session 4:* evals for assignment (right shift, round-robin) and fallback timing.
