# ADR 0003: A two-step human fallback ladder (3 minutes, then 5 more)

- **Status:** Accepted
- **Date:** 2026-12-09

## Problem
The agents can answer and assign a ticket within seconds, but a ticket only gets *fixed* when a person
picks it up. The engineer the roster agent chose may be on a call, on a break or asleep on a night
shift. That was the original business problem: humans on the desk were missing the 5-minute
first-response KPI.

So we need a rule for when the system stops waiting for the assigned engineer and pulls in another
human, and which human. If it waits too long, users wait. If it escalates too fast, people get flooded
with alerts and start ignoring them.

## Decision
The **Fallback Agent** starts a clock when the ticket is assigned (that's when an engineer can first
acknowledge it). It then walks a fixed ladder:

| Time after assignment | If nobody has acknowledged | Why this person |
|---|---|---|
| 0 min | Engineer is notified and asked to acknowledge | Round-robin owner on the current shift |
| **+3 min** | Alert the shift **dispatcher**: "please take it from here" | The desk's human owner for this shift, who can call the engineer, reassign or handle it |
| **+8 min** (3 + 5) | Alert the shift **team lead** | Someone with authority to pull in more people. By now the 5-minute KPI is already missed, so this is a real exception |

- An acknowledgement at any point stops the ladder, and the ticket becomes **"In progress"**.
- Every alert is written to the ticket (`escalations` and `work_notes`) with the time and the person's
  name, so the delay is visible and auditable afterwards.
- The timings are settings in `src/config.py` (`ACK_TIMEOUT_MINUTES`, `TEAM_LEAD_EXTRA_MINUTES`),
  not hard-coded, so the desk can tune them.
- The ladder is plain Python in every mode. Escalation timing must be exact and predictable; it is not a
  language task.

### Why 3 minutes, then 5
- **3 minutes** leaves the dispatcher 2 minutes inside the 5-minute business KPI to act. Any shorter and
  engineers who were simply finishing a sentence would trigger alerts. Any longer and the dispatcher
  has no time left.
- **5 more minutes** gives the dispatcher a fair chance to reach the engineer or take the ticket before
  the team lead is disturbed. A team lead should hear about real exceptions, not routine delays.

## Alternatives considered
1. **No ladder; trust the engineer.** This is the situation we started with: unacknowledged tickets
   just sit. Rejected.
2. **Alert the dispatcher immediately for every ticket.** Safe, but it turns the dispatcher back into the
   bottleneck the agents were meant to remove, and it causes alert fatigue. Rejected.
3. **Auto-reassign to the next engineer instead of alerting a human.** Faster on paper, but it can bounce
   a ticket around a shift where everyone is busy, and nobody takes responsibility. A human decides
   better. Possible future addition *before* the dispatcher step.
4. **Different timers per priority** (e.g. P1 straight to the team lead). Sensible, but not in the brief.
   It's noted as a future option, and easy to add because the timers are settings.

## Consequences
- ✅ No ticket can sit unacknowledged without a named human knowing within 3 minutes.
- ✅ Team leads are only alerted for genuine exceptions (1 in 20 in the simulated fortnight).
- ✅ Every escalation leaves a timestamped trail on the ticket.
- ⚠️ In the simulation, "no acknowledgement" means **nobody** responds, including the dispatcher,
  because the test data only has a yes/no column. Real dispatchers would usually step in before +8 min.
- ⚠️ The ladder is the same for P1 and P4 today (see alternative 4).
- ⚠️ The simulation uses fixed response times (users reply in 30 s, engineers acknowledge in 90 s).
  Real response times vary.
