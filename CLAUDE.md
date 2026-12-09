# CLAUDE.md: Project memory for ai-dispatch-desk

Claude reads this file at the start of every session. It holds the brief, the rules and the
current settings. Keep it up to date when a decision changes.

## Who I'm working with
- The owner is a **non-developer delivery leader** building a public GitHub portfolio project.
- Explain every step in **plain English, as if to a beginner**. Keep the code simple and well commented.
- **Always show a plan first and wait for the owner to say "go"** before creating or changing files.
- **Do not commit or push.** The owner commits and pushes using **GitHub Desktop**. At the end of a
  session, list every file created or changed (one line each) and give GitHub Desktop steps.

## The project
**ai-dispatch-desk** is a clean-room rebuild, using 100% synthetic data, of a pattern the owner led in
production: an agentic AI that answers a 24x7 IT dispatch desk chat (like MS Teams) within seconds,
collects the details, routes the request to the right resolver team using a knowledge base, and assigns
it to whoever is on shift right now, with a human dispatcher as fallback.

**Business problem:** humans on the desk were missing the 5-minute first-response KPI (breaks, naps,
being away from the desk).

## Strict rules
1. **Only made-up data.** The fictional company is **"Acme Global Foods"**. No real client, employer,
   people or systems. Email addresses use the reserved domain `acmeglobalfoods.example`.
2. **Python 3 only**, with as few libraries as possible. Prefer the standard library.
3. **Mock mode first:** rule-based logic, no AI API calls and no API keys. The design must let a later
   **live mode** call the Claude API for the language parts, switched on by a single setting
   (e.g. `MODE = "mock"` or `"live"`).
4. **Never create, ask for or store API keys or secrets.**

## Settings (owner's defaults, may change later)
| Setting | Value |
|---|---|
| Resolver teams (12) | Azure, AWS, GCP, Storage & Backup, Windows, Linux, Database, Citrix, Microsoft 365, DevSecOps, Application Development, Network |
| Intake agent asks for | name, site/country, affected application or system, issue description, business impact (how many users), urgency |
| Priority | P1 to P4 from impact x urgency (see matrix below) |
| Agent first response | within **60 seconds** (business KPI is **5 minutes**) |
| Shifts (IST) | Morning 06:00-14:00, Afternoon 14:00-22:00, Night 22:00-06:00 |
| Handover | 30-minute overlap between shifts |
| Team leads | one team lead per shift (for the whole desk) |
| Assignment | round-robin among the on-shift engineers of the chosen team |
| Fallback step 1 | no engineer acknowledgement within **3 minutes**: alert the human dispatcher ("please take it from here") |
| Fallback step 2 | still no acknowledgement **5 minutes after that**: alert the shift team lead |
| Output | mock ServiceNow-style ticket as JSON, IDs like `INC0010001` |

### Priority matrix (impact x urgency)
Implemented in `src/agents/intake_agent.py` (`PRIORITY_MATRIX`, `COUNT_PATTERNS`, `IMPACT_WORD_RULES`,
`URGENCY_RULES`). Checked against `expected_priority` in `data/test_pings.csv` by the evals.

| Impact \ Urgency | High | Medium | Low |
|---|---|---|---|
| **High**   | P1 | P2 | P3 |
| **Medium** | P2 | P3 | P4 |
| **Low**    | P3 | P4 | P4 |

**Impact** (how many people):
1. A stated number wins: 1-4 people = Low, 5-50 = Medium, 51+ = High ("300 users", "6 of us", "team of 10").
2. Otherwise, words: "whole/entire/all + plant/site/office..." or "all customers" = High;
   "some customers/users" or "our/the ... team" = Medium; "only me", "my laptop", "nobody affected",
   "new joiner" = Low.
3. Otherwise unknown, so the agent asks.

**Urgency** (checked in this order, first match wins):
1. Low: "not urgent", "no rush", "just letting you know"
2. High: "urgent", "down", "outage", "no workaround", "nobody can", "tonight", a deadline today ("before 02:00")
3. Medium: a workaround or degraded service ("workaround", "for now", "manually", "still works", "slow")
4. High: work stopped ("blocked", "cannot", "can't", "stopped")
5. Low: a deadline on a later day ("by Friday", "starts on Monday") or a request ("please give...")
6. Otherwise unknown, so the agent asks.

## Confirmed decisions (owner, session 2)
- **One team lead per shift** covers the whole desk (not one per team).
- **One human dispatcher per shift** is the first fallback contact.
- **Handover:** the outgoing shift stays 30 minutes extra (overlap windows 06:00-06:30, 14:00-14:30,
  22:00-22:30). During the overlap, **new tickets go to the incoming shift**; the outgoing shift is backup.
- **Night shift is dated by the day it starts** (22:00 on that date to 06:00 the next day).
- **Ask, don't guess** (docs/adr/0002): the agent commits to a team or priority only with clear evidence;
  otherwise it asks. After 2 unanswered asks it creates the ticket anyway, flagged for the dispatcher.
- Name and site come from the **chat profile** (as MS Teams provides); the agent asks only if missing.

## How the intake agent is built (session 2)
- `src/config.py` holds `MODE = "mock"` and other settings. `"live"` currently raises a clear
  "planned for session 5" error.
- `src/agents/intake_agent.py` has 4 parts: settings + priority matrix · routing (plain Python, all modes)
  · `MockBrain` (language parts: greeting detection, impact/urgency reading, reply writing; to be swapped
  for a `ClaudeBrain` with the same methods) · `IntakeAgent` (asks for missing fields, builds the ticket).
- Routing score: +3 for the exact application name, +1 per keyword. Confident only if the top team has
  at least 1 point and strictly more than any other team.
- The ticket is ServiceNow-style: `number` INCxxxxxxx, `state` "New - unassigned", `assignment_group`,
  `cmdb_ci` (application), `impact`/`urgency` as "1 - High" etc., `priority` P1-P4, `work_notes` explaining
  every decision, `chat_transcript`.
- **Honesty rule:** no ping IDs or test-specific answers in agent code (an eval checks this).
- **Known mock-mode gaps** (from a blind check on 10 unseen messages, 8/10 routed as expected):
  "reset my password" doesn't match the keyword "password reset", and "Outlook… invoices" ties
  Microsoft 365 with Application Development. In both cases the agent asks rather than misroutes.

## Folder map
| Path | Purpose |
|---|---|
| `src/agents/` | The agents. `intake_agent.py` is built (session 2); assignment and fallback come next |
| `src/config.py` | Settings, including `MODE` (mock/live) |
| `src/run_intake.py` | Plays one test ping as a conversation in the terminal |
| `mock_teams/` | A fake chat window standing in for MS Teams, for demos |
| `data/` | Synthetic data: `roster.csv`, `knowledge_base.csv`, `test_pings.csv`, `followups.csv` (see `data/README.md`) |
| `evals/` | Automated scoring: `test_intake.py` grades the intake agent on all 20 test pings |
| `docs/adr/` | Architecture Decision Records: short notes on *why* we chose something |
| `.github/workflows/` | GitHub Actions: automatic checks on every push |

## Roadmap (5 sessions; sessions 2-5 are a proposal)
1. **Done:** project memory, folders, synthetic data, placeholder README.
2. **Done:** intake agent (mock mode): greet, ask for missing details, route via the knowledge base,
   priority, draft ticket. Scorecard: team 20/20, priority 20/20, first reply under 60s 20/20.
3. Assignment agent: shift-aware round-robin (with handover rule), fallback timers (dispatcher at
   +3 min, team lead at +8 min), ticket moves from "New - unassigned" to assigned.
4. Mock Teams chat demo; extend the evals to assignment and fallback.
5. Live-mode switch (Claude API for the language parts, no keys in the repo), GitHub Actions, final README.

## Handy commands
- Rebuild the roster: `python3 data/generate_roster.py`
- List the test pings: `python3 -m src.run_intake`
- Play one conversation: `python3 -m src.run_intake PING006` (add `--no-profile` to make it ask name/site; `all` plays all 20)
- Run the scorecard: `python3 -m evals.test_intake`
