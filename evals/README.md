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

It ends with a scorecard like:
```
Team correct 20/20, Priority correct 20/20, First reply under 60s 20/20
Holdout (unseen, first reply only): Team correct 8/10, Priority correct 10/10, First reply under 60s 10/10
```

## holdout_pings.csv: 10 "unseen" pings
The rules were written while looking at the 20 test pings, so a high score on them partly reflects
that. The holdout set checks how the agent copes with **wording it was not built around**. The
expected answers were written down *before* the agent was ever run on these messages.

- Graded on the agent's **first reply only** (there are no scripted follow-ups). A real team or priority
  must already be decided; `NEEDS_INTAKE` means the agent must ask.
- The holdout line is **reported, not enforced**: misses don't fail the test run (only the 60-second
  check does).
- **Rule: never change the agent's rules just to fix a holdout miss.** That would turn the holdout
  into more training examples and its score would stop meaning anything. Fix the underlying weakness
  in a general way, then check the score moves; or add new unseen pings.

Known holdout misses (session 2): `HOLD002` ("Outlook… invoices" ties Microsoft 365 with Application
Development) and `HOLD005` ("reset my password" doesn't match the keyword "password reset"). In both
cases the agent asks instead of misrouting.

## test_assignment.py: grades the roster, hand-off and fallback ladder
```
python3 -m evals.test_assignment
```
It runs all 20 pings through the whole desk (in time order, sharing one roster), then checks:

| Check | How it's marked |
|---|---|
| **Right person** | The assigned person is an *engineer* in the ticket's team, and is on shift at that moment. Checked straight against `data/roster.csv` with the test's own time arithmetic, not the Roster Agent's code. |
| **Handover** | The two handover pings go to the shift that started under 30 minutes earlier (the incoming one). |
| **Fallback ladder** | Acknowledged tickets: "In progress", no escalation. Unacknowledged: dispatcher at +3 min, team lead at +8 min. |
| **PING009** | Dispatcher alerted at 02:18 and team lead at 02:23, and they're the actual people on the Night shift of 17 Dec. |
| **Agents talk** | Every ticket shows an Intake → Roster request and a Roster → Intake reply. |
| **Round-robin fair** | 7 made-up tickets in one shift split 3/2/2 in strict rotation; a new shift starts fresh. |
| **Shift boundaries** | 05:59, 06:00, 13:59, 14:00, 22:00, 23:59, after midnight, and a date outside the roster. |

**Do the tests catch real bugs?** In session 3 we broke the code on purpose three times, in memory
only: handover tickets sent to the outgoing shift, a 4-minute timer, and no rotation. Each break made
at least one test fail.

## test_demo_page.py: checks the demo page
```
python3 -m evals.test_demo_page
```
Builds the demo page in memory and checks it has the synthetic-data label, the KPI strip and all 20
conversations (each with chat, agent-to-agent messages and an assignment on the timeline). It also checks
that PING009 shows both alerts (02:18, 02:23), that the page **loads nothing from the internet**, and that
no message can break out of the page's data block.

## Run everything
```
python3 -m unittest discover -s evals -t . -p "test_*.py"
```
This is exactly what GitHub runs on every push (`.github/workflows/ci.yml`). If any test fails, the CI
run fails and the README badge turns red.
