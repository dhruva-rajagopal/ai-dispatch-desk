# ADR 0002: When unsure, the agent asks instead of guessing

- **Status:** Accepted
- **Date:** 2026-12-09

## Problem
Many chat messages to the dispatch desk are too vague to route: *"system is slow"*, *"cant login"*,
or just *"hi"*. Some mention two possible areas at once: *"Teams calls are choppy… packet loss
since the ISP change"* could belong to Microsoft 365 or to Network.

If the agent guesses wrong, the ticket lands in the wrong team's queue. That team then has to notice,
reassign it and hand it back. In practice, one misroute can cost more time than the 5-minute KPI
the agent was built to protect. A wrong *priority* is just as bad: a guessed P4 that is really a P1
means a major outage waits in a low-priority queue.

## Decision
The intake agent only commits to a team or a priority when the message gives it clear evidence:
- **Team:** only if the best team scores at least 1 point in the knowledge-base lookup **and** beats
  every other team. With no match, it asks *"Which application or system is affected?"* On a tie,
  it names the tied options: *"Is it about Teams Chat and Meetings or Site WAN Links?"*
- **Priority:** only once both impact (how many people) and urgency (how stuck they are) are known.
  Otherwise it asks for whichever is missing.
- It asks **one short question at a time** and never re-asks for something already given.
- **Safety net:** after 2 unanswered attempts at the same question, it stops asking, creates the ticket
  anyway and flags it for the human dispatcher. Unknown impact or urgency is assumed Medium and marked
  "provisional".
- Every decision is written into the ticket's **work notes** with the words that triggered it,
  so a human can check the reasoning.

## Alternatives considered
1. **Always pick the best guess.** Fastest reply, but vague messages get misrouted, and the evals would
   reward lucky guesses. Rejected.
2. **Send every unclear message straight to the human dispatcher.** Safe, but it brings back the very
   problem we're solving: the human may be away, and the user waits. Rejected.
3. **Ask all six questions up front, every time.** Simple, but slow and irritating for someone who has
   already explained a P1 outage in detail. Rejected in favour of asking only for what is missing.

## Consequences
- ✅ Fewer misrouted tickets; the evals check that the agent *asks* on the vague pings.
- ✅ The agent still replies within milliseconds. Asking a question counts as a first response.
- ✅ The work notes make each decision easy to audit.
- ⚠️ Vague messages take a couple more chat turns before a ticket exists.
- ⚠️ In mock mode, "unsure" comes from keyword rules, so the agent sometimes asks when a human would know
  straight away (e.g. *"reset my password"* doesn't match the keyword "password reset"). Live mode
  should reduce this, and the same ask-don't-guess rule will still apply.
