# data/: Synthetic data

Everything here is **made up** for the fictional company *Acme Global Foods*. No real people, clients
or systems. Email addresses use `acmeglobalfoods.example`, a reserved domain that can never be real.

You can open any `.csv` file in Excel, Numbers or Google Sheets.

---

## roster.csv: who is on shift
2 weeks (Mon 14 Dec to Sun 27 Dec 2026), 3 shifts a day, 1,596 rows, 114 people.

| Column | Meaning |
|---|---|
| `date` | Day the shift **starts**. A Night shift dated 17 Dec runs 22:00 on 17 Dec to 06:00 on 18 Dec. |
| `day` | Mon, Tue, ... |
| `shift` | Morning / Afternoon / Night |
| `shift_start_ist`, `shift_end_ist` | Nominal shift times in India Standard Time |
| `team` | One of the 12 resolver teams, or `All teams` for desk-wide roles |
| `person_id` | Unique ID, e.g. `E001` |
| `name`, `email` | Fictional person |
| `role` | `Engineer`, `Shift Team Lead` (one per shift) or `Dispatcher` (the human fallback, one per shift) |

Each shift has 3 engineers per team (36 engineers) + 1 team lead + 1 dispatcher.
Simplifications: everyone keeps the same team and shift for both weeks, and days off aren't modelled.
The 30-minute handover overlap is a rule applied in code, not extra rows here.

**Don't edit this file by hand.** Change the settings at the top of `generate_roster.py` and run
`python3 data/generate_roster.py` to rebuild it.

---

## knowledge_base.csv: which team fixes which application
40 fictional applications, each mapped to exactly one resolver team.

| Column | Meaning |
|---|---|
| `app_id` | e.g. `APP001` |
| `application` | Fictional app name, e.g. *HarvestERP*, *ColdChain Tracker* |
| `description` | What it does, in one line |
| `resolver_team` | The team that fixes it |
| `business_criticality` | High / Medium / Low (context for later; priority itself comes from impact x urgency) |
| `keywords` | Words a user might type, separated by `;`. Mock mode matches messages against these. |

---

## test_pings.csv: 20 chat messages to test the agent
Each row is a message a user sends to the desk, **plus the answer we expect**. The evals use these
expected answers to grade the agent.

| Column | Meaning |
|---|---|
| `ping_id` | e.g. `PING001` |
| `sent_at_ist` | When the message arrives (IST); decides which shift gets the ticket |
| `sender_name`, `site_country` | The fictional user and where they are |
| `scenario` | `greeting_only`, `vague`, `detailed`, `p1_outage`, `handover`, `no_acknowledgement`, `service_request` |
| `message` | What the user typed |
| `expected_team` | Correct resolver team, or `NEEDS_INTAKE` if the agent must ask before it can know |
| `expected_priority` | P1-P4, or `NEEDS_INTAKE` if impact/urgency are missing and must be asked |
| `engineer_acknowledges` | `yes`, or `no` to trigger the fallback (dispatcher at +3 min, team lead at +8 min) |
| `notes` | Why that answer is correct, and any trap in the message |

Mix: 2 bare greetings, 3 vague, 10 detailed, 1 P1 outage, 2 at handover times, 1 where nobody
acknowledges, 1 service request. Expected priorities: 1 x P1, 4 x P2, 5 x P3, 5 x P4, 5 to be asked.

---

## followups.csv: the pretend user's answers
Some pings can't be finished from the first message alone (e.g. "hi", "cant login"). The agent asks
questions, and this file holds the replies a real user might type, so every test conversation can
finish without a human.

| Column | Meaning |
|---|---|
| `ping_id` | Which test ping this reply belongs to |
| `asked_field` | What the agent asked about: `issue`, `application`, `impact` or `urgency` |
| `user_reply` | What the user says back, in their own words (never the team name) |

Name and site answers come from `test_pings.csv` (`sender_name`, `site_country`). If the agent asks
something that isn't scripted here, the pretend user replies "I'm not sure, sorry." That tests the
agent's safety net.
