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
- **Impact:** Low = 1-4 users · Medium = 5-50 users or one team · High = 51+ users, a whole site, or external customers
- **Urgency:** Low = can wait / no deadline · Medium = degraded, workaround exists · High = work stopped, no workaround, or a hard deadline today

| Impact \ Urgency | High | Medium | Low |
|---|---|---|---|
| **High**   | P1 | P2 | P3 |
| **Medium** | P2 | P3 | P4 |
| **Low**    | P3 | P4 | P4 |

### Assumptions made in session 1 (to confirm with the owner)
- "One team lead per shift" means **one lead for the whole desk** per shift, not one per team.
- The roster also includes **one human dispatcher per shift**, so the fallback has someone to alert.
- The roster stores nominal shift times. The **outgoing shift stays 30 minutes extra** (overlap windows
  06:00-06:30, 14:00-14:30, 22:00-22:30). During the overlap, new tickets go to the **incoming** shift
  and the outgoing shift is the backup.
- Night shift rows are dated by the day the shift **starts** (22:00 on that date to 06:00 the next day).

## Folder map
| Path | Purpose |
|---|---|
| `src/agents/` | The agents: intake, routing, assignment, fallback (from session 2) |
| `mock_teams/` | A fake chat window standing in for MS Teams, for demos |
| `data/` | Synthetic data: `roster.csv`, `knowledge_base.csv`, `test_pings.csv` (see `data/README.md`) |
| `evals/` | Automated scoring of the agent against `data/test_pings.csv` |
| `docs/adr/` | Architecture Decision Records: short notes on *why* we chose something |
| `.github/workflows/` | GitHub Actions: automatic checks on every push |

## Roadmap (5 sessions; sessions 2-5 are a proposal)
1. **Done:** project memory, folders, synthetic data, placeholder README.
2. Intake agent (mock mode): greet, ask for missing details, work out priority.
3. Routing (knowledge base), shift-aware round-robin assignment, fallback timers, mock ticket JSON.
4. Mock Teams chat demo and evals that score the agent on the 20 test pings.
5. Live-mode switch (Claude API for the language parts, no keys in the repo), GitHub Actions, final README.

## Handy commands
- Rebuild the roster: `python3 data/generate_roster.py`
