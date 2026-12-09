# AI Dispatch Desk

[![CI](https://github.com/dhruva-rajagopal/ai-dispatch-desk/actions/workflows/ci.yml/badge.svg)](https://github.com/dhruva-rajagopal/ai-dispatch-desk/actions/workflows/ci.yml)

**An agentic AI that answers a 24x7 IT dispatch chat within seconds, routes each request to the right
resolver team and assigns it to whoever is on shift, with humans as the safety net.**

> Clean-room rebuild, on 100% synthetic data, of an agentic AI pattern I led in production for a global client's 24x7 IT dispatch desk. No client code, data or names are used.

## See it in action

**▶ Live demo: https://dhruva-rajagopal.github.io/ai-dispatch-desk/demo/**
It shows 20 simulated conversations. Click one to see the chat, the agents handing work to each other,
and the escalation timeline.

[![Teams-style demo: chat on the left, agent messages and escalation timeline on the right](docs/images/demo.png)](https://dhruva-rajagopal.github.io/ai-dispatch-desk/demo/)

## The business problem

- **The 5-minute first-response KPI was being missed.** People reporting IT issues in chat waited too long for anyone to reply.
- **Humans can't watch a chat 24x7.** Dispatchers take breaks and step away, and shift changes leave gaps, especially overnight.
- **Misrouted tickets bounce between teams.** A ticket sent to the wrong resolver team gets reassigned, sometimes more than once, while the clock keeps running.

## Results (simulated on synthetic data)

The latest run covered 20 synthetic chat requests over a simulated fortnight for the fictional company *Acme Global Foods*,
in mock mode (rules only, no AI model calls). The full report is in [reports/run_summary.md](reports/run_summary.md).

| What was measured | Result | Context |
|---|---|---|
| First reply from the agent | **20/20 under 60 seconds** (slowest: under 1 second) | Business KPI is 5 minutes |
| Auto-assigned to an on-shift engineer | **20/20 (100%)** | Right team, right shift, taking turns |
| Escalated to the human dispatcher | **1/20 (5%)** | No acknowledgement within 3 minutes |
| Escalated to the shift team lead | **1/20 (5%)** | Still none 5 minutes later |
| Misrouted tickets | **0/16** | Out of the 16 requests with a known correct team |
| User's first message → engineer acknowledges | **average 1 min 47 s** (longest 3 min 00 s); **19/19 within 5 min** | Includes simulated reply times |
| Routing and priority: development set | **20/20 team · 20/20 priority** | The 20 requests the rules were built with |
| Routing and priority: **unseen** requests | **8/10 team · 10/10 priority** | Both misses were safe (see below) |

*These numbers come from a simulation with fixed synthetic data and assumed response times: users reply
in 30 seconds and engineers acknowledge in 90 seconds. They show the design works end to end. They are
not production measurements.*

## Architecture

```mermaid
flowchart TD
    U["User in chat"] --> IA["Intake Agent<br/>greets · asks · routes · sets priority"]
    KB[("Knowledge base<br/>40 apps → 12 teams")] -.-> IA
    IA -- "please assign this ticket" --> RA["Roster Agent<br/>who is on shift · takes turns"]
    RS[("Shift roster<br/>3 shifts · 12 teams")] -.-> RA
    RA -- "assigned: please acknowledge" --> E["On-shift engineer"]
    E -- "acknowledges" --> T["Ticket: In progress"]
    RA -.-> FA["Fallback Agent<br/>watches the clock"]
    FA -- "no acknowledgement in 3 min" --> D["Shift dispatcher<br/>please take it from here"]
    FA -- "still none after 5 more min" --> L["Shift team lead"]
```

The three agents talk to each other with explicit messages, so every hand-off is visible in the demo
and recorded on the ticket.

## How it works

1. **A user posts in the chat.** The Intake Agent replies within seconds, saying it is a virtual assistant. It asks only for what's still missing: site, affected application, what's wrong, how many people are affected, and how urgent it is.
2. **It works out the team and the priority.** It looks the application up in a knowledge base of 40 applications across 12 resolver teams, and sets P1–P4 from impact × urgency. **If it isn't sure, it asks instead of guessing.**
3. **It creates a ticket** (ServiceNow-style, e.g. `INC0010001`) with work notes explaining every decision: which words pointed to which team, and why it chose that priority.
4. **The Roster Agent assigns it** to an engineer in that team who is on shift right now, taking turns within the shift. New work during a shift handover goes to the incoming shift, and night shifts that cross midnight are handled. The user is told who has their ticket.
5. **The Fallback Agent makes sure a human picks it up.** When the engineer acknowledges, the ticket becomes "In progress". If they don't, the shift dispatcher is alerted after 3 minutes, and the shift team lead 5 minutes after that.

## Guardrails and human-in-the-loop

- **Ask, don't guess.** The agent only commits to a team or a priority when the message gives clear evidence. Otherwise it asks a short question. If it still has no answer after two tries, it hands the ticket to a human dispatcher. ([ADR 0002](docs/adr/0002-ask-dont-guess.md))
- **Human fallback ladder.** No ticket can sit unacknowledged without a named person knowing: the dispatcher at 3 minutes, then the team lead at 8. ([ADR 0003](docs/adr/0003-human-fallback-ladder.md))
- **Mock mode first.** The language parts use simple, predictable rules, with no AI calls. A single setting is reserved for a later "live mode" that uses Claude for language only. Routing, rosters and escalation always stay as plain, auditable code. ([ADR 0001](docs/adr/0001-mock-mode-first.md))
- **No secrets.** There are no API keys or passwords anywhere in the code or its automation.
- **Synthetic data only.** The company, people, applications and conversations are all made up. Email addresses use a reserved domain that can never be real.
- **Transparent by design.** The agent says it is a virtual assistant, and every decision and escalation is written on the ticket with a timestamp.

## How it is evaluated

- **Development set: 20 chat requests with expected answers.** They include bare greetings, vague messages, detailed reports, a P1 outage, two sent at shift handover, and one where no engineer responds. The rules were written while looking at these, so the perfect score here is **optimistic**.
- **Unseen holdout set: 10 more requests.** Their expected answers were written down *before* the agent first saw them, and they are never used to tune the rules. This is the fairer measure: **8/10 team, 10/10 priority**.
- **The 2 holdout misses were safe misses.** In both, the agent asked a clarifying question instead of sending the ticket to the wrong team:
  - *"Outlook keeps crashing… we can't send invoices"*: "Outlook" points to Microsoft 365 and "invoices" points to the finance application. That's a tie, so it asked which one.
  - *"Can you reset my password?"*: the knowledge base says "password reset", and simple keyword matching misses the reworded phrase, so it asked which system. Better language understanding (live mode) should fix this kind of miss.
- **Assignment and escalation checks:** 20/20 tickets went to an on-shift engineer in the right team, both handover requests went to the incoming shift, and the escalation ladder fired at exactly 3 and 8 minutes.
- **20 automated tests run on every change** (GitHub Actions, badge above). The code was also broken on purpose to confirm the tests catch real bugs.
- **Known limitations:** the rotation is fair within a shift, but every shift starts again with the same engineer, so over a fortnight the first engineer on each shift gets more tickets. Response times in the simulation are assumed, not measured.

## Cost

| Item | Cost |
|---|---|
| Mock mode (this repository) | **$0**: no AI model calls, no paid services |
| GitHub Actions and GitHub Pages | **$0**: free for public repositories on GitHub-hosted runners |
| Live mode (Claude API for the language parts) | **To be measured** once live mode is built |

## Roadmap (planned - not built yet)

Nothing in this section exists yet. Each enhancement moves through three phases, so the agent earns
trust step by step before it is allowed to change anything:

- **Phase 1 - Guide:** the agent answers with SOP steps, no system access.
- **Phase 2 - Read:** read-only API access to diagnose.
- **Phase 3 - Act:** the agent makes changes, always behind human approval and with an audit log.

**Platform foundations**

- **Claude for language understanding** (live mode): Claude reads messages and writes replies in place of the keyword rules, while routing, rosters and escalation stay deterministic.
- **A real Microsoft Teams bot** in place of the demo page.
- **ServiceNow API integration** to create and update real incidents.
- **A live shift roster** from Teams Shifts or a SharePoint list, instead of a file.
- **Monitoring and a weekly KPI review**: dashboards for first-reply time, escalations and misroutes, reviewed weekly with the desk leads, plus fresh unseen test requests added every week.

| # | Enhancement | What the agent would do | Phase | Needs API / integration | Human control |
|---|---|---|---|---|---|
| 1 | Password reset and account unlock | Verify identity, unlock or reset, confirm | 1 → 3 | Yes: Microsoft Entra ID (Graph API) | MFA identity check, audit log |
| 2 | Access requests (group, shared mailbox, app role) | Collect details, get manager approval, grant access | 1 → 3 | Yes: Graph API, ServiceNow catalog | Manager approval before any change |
| 3 | Joiner / mover / leaver | Create, change or remove access from an HR trigger | 3 | Yes: Workday, Graph API, ServiceNow | HR record is the source of truth |
| 4 | VM provisioning from approved templates | Check budget and policy, create the VM, tag the cost owner | 2 → 3 | Yes: Terraform / Azure, AWS, GCP APIs | Approval and cost check first |
| 5 | Repository creation with standard guardrails | Apply the template, branch protection, security scans on | 3 | Yes: Azure DevOps or GitHub API | Owner approval, standard template only |
| 6 | Pipeline failure first look (DevSecOps) | Read the failed log, match known causes, suggest a fix | 2 | Yes, read-only: Azure DevOps or GitHub API | Suggests only; an engineer applies the fix |
| 7 | Disk space and storage quota alerts | Run the cleanup SOP, or raise an extension change | 2 → 3 | Yes: monitoring and cloud APIs | Change record for extensions |
| 8 | Backup failure re-runs and restore requests | Re-run failed jobs, carry out restores | 2 → 3 | Yes: backup tool API | Every restore needs approval |
| 9 | Major-incident detection | Merge many similar pings into one P1, alert the major-incident manager | 1 | No: uses desk data | Major-incident manager confirms |
| 10 | Automatic shift handover notes | Summarise open tickets, escalations and risks for the incoming shift | 1 | No: uses desk data | Outgoing team lead reviews |

*Certificate expiry is handled by a separate project: cert-lifecycle-agent (coming next).*

## Run it yourself

You need Python 3.9 or newer. There's nothing to install.

```bash
git clone https://github.com/dhruva-rajagopal/ai-dispatch-desk.git
cd ai-dispatch-desk
```

```bash
python3 -m src.run_desk PING009                              # one request end to end, with its escalation timeline
python3 -m src.simulate_day                                  # all 20 requests -> reports/run_summary.md + the demo page
python3 -m unittest discover -s evals -t . -p "test_*.py"    # all 20 automated tests
```

## Repo map

| Folder | What's inside |
|---|---|
| `src/agents/` | The three agents (Intake, Roster, Fallback) and the message format they share |
| `src/` | Settings, the "desk" that connects the agents, and the scripts you run |
| `data/` | Synthetic data: shift roster, knowledge base, 20 test chat requests, scripted user replies |
| `evals/` | Automated tests and the unseen holdout set |
| `reports/` | The latest simulated run summary (generated) |
| `docs/demo/` | The Teams-style demo page (generated, published with GitHub Pages) |
| `docs/adr/` | Architecture decision records: why the key choices were made |
| `docs/images/` | The screenshot used in this README |
| `.github/workflows/` | Automation: tests on every change, plus a daily demo run |
| `mock_teams/` | Placeholder from the original plan; the Teams-style demo lives in `docs/demo/` |

## Author

Built by **Dhruva Rajagopal** · [LinkedIn](https://www.linkedin.com/in/dhruva900/)
