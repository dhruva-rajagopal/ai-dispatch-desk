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
- **Holdout set:** `evals/holdout_pings.csv` holds 10 pings the rules were not written against (expected
  answers fixed before the first run). Graded on the first reply only; reported as a second scorecard
  line, not enforced. **Never tune rules just to fix a holdout miss**; fix the general weakness or add
  new unseen pings instead.
- **Known mock-mode gaps** (holdout, session 2: team 8/10, priority 10/10): HOLD005 "reset my password"
  doesn't match the keyword "password reset", and HOLD002 "Outlook… invoices" ties Microsoft 365 with
  Application Development. In both cases the agent asks rather than misroutes.

## How assignment and the fallback ladder are built (session 3)
- **Three agents talk with messages** (`src/agents/messages.py`: time, from, to, kind, text, data):
  Intake Agent → Roster Agent "please assign"; Roster Agent → Intake Agent "assigned to X, because…";
  Roster Agent → engineer "please acknowledge"; Fallback Agent → dispatcher / team lead alerts.
  `src/desk.py` wires them together for one ping and keeps every message on a **timeline**.
- **Roster Agent** (`roster_agent.py`): a ticket belongs to the shift whose start passed most recently
  (= the incoming shift during handover; the outgoing shift is reported as backup until +30 min).
  Night shifts are dated by their start day. Outside the roster dates it replies `no_roster`.
  Teams with no engineers on the roster (e.g. the human-review group) go to the shift dispatcher.
- **Round-robin:** a counter per (shift date, shift, team). Within one shift, counts never differ by more
  than 1. Each shift starts fresh at the first engineer on the list.
- **Fallback Agent** (`fallback_agent.py`, ADR 0003): the clock starts at **assignment**. Ack within 3 min
  → "In progress". Otherwise dispatcher at +3, team lead at +8. Recorded in `escalations` and `work_notes`.
- **Ticket states:** New - unassigned → Assigned - awaiting acknowledgement → In progress /
  Escalated - dispatcher alerted → Escalated - team lead alerted.
- **Simulated clock** (`src/config.py`): user replies take 30 s, engineers who acknowledge do so in 90 s.
  `engineer_acknowledges = no` means nobody acknowledges at all (not even the dispatcher).
- **Known limitation, raised with the owner (session 3):** because every shift restarts its rotation,
  the first engineer on each shift gets every "first ticket". In the simulated fortnight, Quentin Acharya
  and Zara Jansen got 3 tickets each and their teammates none. Fair *within* a shift (as specified),
  not *across* shifts. The owner hasn't decided yet whether to carry rotation across days.
- Engineers are assumed available for their whole shift (the roster has no breaks or leave).

## CI and the demo page (session 4)
- `.github/workflows/ci.yml` (every push and PR, GitHub-hosted ubuntu, Python 3.12, read-only permissions):
  runs all evals with `set -o pipefail` (**fails the run if any test fails**), then (`if: always()`)
  runs `src.simulate_day`, appends `reports/run_summary.md` + the raw eval output (in a `<details>` block,
  which has the assignment scorecard) to `$GITHUB_STEP_SUMMARY`, warns if `reports/` or `docs/demo/`
  differ from the committed copy, and uploads both as the artifact `dispatch-desk-reports`.
- `.github/workflows/demo-run.yml` "Daily demo run - 20 synthetic pings": cron `0 3 * * *` (08:30 IST) +
  `workflow_dispatch`; same simulation and summary; artifact `daily-demo-run`. Deterministic output.
- `src/demo_page.py` builds `docs/demo/index.html` (called by `simulate_day.py`): one self-contained page
  (inline CSS/JS, data as JSON in `<script type="application/json">`, `</` escaped, all text inserted via
  `textContent`). Teams-*like* look but no real product name or logo. Deep links: `#PING009`.
- `docs/index.html` redirects to `demo/`; `docs/.nojekyll` makes Pages serve files as-is.
- GitHub Pages: deploy from branch `main`, folder `/docs`. URL: https://dhruva-rajagopal.github.io/ai-dispatch-desk/demo/
- **After any code change:** run `python3 -m src.simulate_day` and commit `reports/` and `docs/demo/`, or the
  public page goes stale (CI warns but does not fail).
- Tested locally with Apple's Python 3.9 as well as 3.15. Apple's Python caches bytecode in
  `~/Library/Caches/com.apple.python` (not `__pycache__`); stale cache entries can mislead local experiments.

## Folder map
| Path | Purpose |
|---|---|
| `src/agents/` | The agents: `intake_agent.py`, `roster_agent.py`, `fallback_agent.py`, plus `messages.py` (shared message format) |
| `src/desk.py` | Runs one ping end to end on a simulated clock and builds the timeline |
| `src/run_desk.py` | Prints one ping's timeline in the terminal |
| `src/simulate_day.py` | Runs all 20 pings and writes `reports/run_summary.md` and `docs/demo/index.html` |
| `src/demo_page.py` | Builds the Teams-style demo page |
| `docs/demo/index.html` | Generated demo page, published by GitHub Pages; don't edit by hand |
| `reports/` | Generated reports (`run_summary.md`); don't edit by hand |
| `src/config.py` | Settings, including `MODE` (mock/live) |
| `src/run_intake.py` | Plays one test ping as a conversation in the terminal |
| `mock_teams/` | A fake chat window standing in for MS Teams, for demos |
| `data/` | Synthetic data: `roster.csv`, `knowledge_base.csv`, `test_pings.csv`, `followups.csv` (see `data/README.md`) |
| `evals/` | Automated scoring: `test_intake.py` (intake, dev + holdout), `test_assignment.py` (roster, hand-off, fallback ladder), `test_demo_page.py` (demo page) |
| `docs/adr/` | Architecture Decision Records: short notes on *why* we chose something |
| `.github/workflows/` | GitHub Actions: `ci.yml` (every push/PR) and `demo-run.yml` (daily + manual) |

## Roadmap
1. **Done:** project memory, folders, synthetic data, placeholder README.
2. **Done:** intake agent (mock mode): greet, ask for missing details, route via the knowledge base,
   priority, draft ticket. Scorecard: team 20/20, priority 20/20, first reply under 60s 20/20;
   holdout (unseen): team 8/10, priority 10/10, first reply 10/10.
3. **Done:** Roster Agent (shift lookup, handover, midnight, round-robin), agent-to-agent messages,
   Fallback Agent (dispatcher +3 min, team lead +8 min), end-to-end timeline, fortnight simulation report.
   Assignment scorecard: 20/20 right on-shift engineer, handover 2/2, ladder 20/20, PING009 02:18/02:23,
   round-robin fair, boundaries 8/8.
4. **Done:** GitHub Actions CI (all evals gate the run; report on the job summary; artifact), daily +
   manual demo run, Teams-style demo page (`docs/demo/index.html`) for GitHub Pages, CI badge.
   20 tests on Python 3.9 and 3.15.
5. **Done:** final reviewer README (for hiring managers and interviewers, not developers): context line,
   live demo + screenshot, business problem, results table, Mermaid architecture, how it works, guardrails,
   evaluation (dev vs holdout), cost, roadmap (planned - not built), run commands, repo map, author.
6. *Later:* live mode with the Claude API for the language parts only (a `ClaudeBrain` with the same methods
   as `MockBrain`; no keys in the repo; measure cost per conversation and re-run the dev + holdout evals).

## README rules (session 5)
- `README.md` is written for **reviewers (hiring managers, interviewers), not developers**: the first two
  screens must make sense without reading code.
- Use **only real numbers** from the latest `reports/run_summary.md` and test output; label them
  "simulated on synthetic data". If results change, update the README results table to match.
- The context line is fixed wording from the owner: "Clean-room rebuild, on 100% synthetic data, of an agentic
  AI pattern I led in production for a global client's 24x7 IT dispatch desk. No client code, data or names are used."
- Live-mode cost stays "to be measured" until it has really been measured; never invent numbers.
- Screenshot: `docs/images/demo.png` (owner-supplied; it has a stray browser-extension button at the top right,
  so a clean replacement was offered but not yet accepted).

## Product roadmap (planned - NOT built)
Shown in the README section "Roadmap (planned - not built yet)". **Nothing here exists.** Never describe any
of it as built, and never report results for it, until it has really been built and tested.

**Phases** (every enhancement moves through them, earning trust before access):
1. **Guide:** the agent answers with SOP steps, no system access.
2. **Read:** read-only API access to diagnose.
3. **Act:** the agent makes changes, always behind human approval and with an audit log.

**Platform foundations:** Claude for language understanding (live mode, session 6) · a real Microsoft Teams bot ·
ServiceNow API integration · a live shift roster from Teams Shifts or SharePoint · monitoring and a weekly KPI review.

| # | Enhancement | Phase | Integration | Human control |
|---|---|---|---|---|
| 1 | Password reset and account unlock | 1 → 3 | Microsoft Entra ID (Graph API) | MFA identity check, audit log |
| 2 | Access requests (group, shared mailbox, app role) | 1 → 3 | Graph API, ServiceNow catalog | Manager approval before any change |
| 3 | Joiner / mover / leaver | 3 | Workday, Graph API, ServiceNow | HR record is the source of truth |
| 4 | VM provisioning from approved templates | 2 → 3 | Terraform / Azure, AWS, GCP APIs | Approval and cost check first |
| 5 | Repository creation with standard guardrails | 3 | Azure DevOps or GitHub API | Owner approval, standard template only |
| 6 | Pipeline failure first look (DevSecOps) | 2 | Read-only Azure DevOps or GitHub API | Suggests only; an engineer applies the fix |
| 7 | Disk space and storage quota alerts | 2 → 3 | Monitoring and cloud APIs | Change record for extensions |
| 8 | Backup failure re-runs and restore requests | 2 → 3 | Backup tool API | Every restore needs approval |
| 9 | Major-incident detection (merge similar pings into one P1) | 1 | None (desk data) | Major-incident manager confirms |
| 10 | Automatic shift handover notes | 1 | None (desk data) | Outgoing team lead reviews |

**Certificate expiry** is a separate project, **cert-lifecycle-agent** (the owner's next project), not part of this repo.

## Handy commands
- Rebuild the roster: `python3 data/generate_roster.py`
- List the test pings: `python3 -m src.run_intake`
- Play one conversation: `python3 -m src.run_intake PING006` (add `--no-profile` to make it ask name/site; `all` plays all 20)
- Run the intake scorecard: `python3 -m evals.test_intake`
- Run the assignment scorecard: `python3 -m evals.test_assignment`
- Run every test: `python3 -m unittest discover -s evals -t . -p "test_*.py"`
- One ping end to end (timeline): `python3 -m src.run_desk PING009` (`all` runs all 20)
- Simulate the fortnight and write the report + demo page: `python3 -m src.simulate_day`
- Open the demo page locally: `open docs/demo/index.html` (macOS)
