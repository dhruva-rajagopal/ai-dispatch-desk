# ADR 0001: Build in mock mode first, add live mode behind a setting

- **Status:** Accepted
- **Date:** 2026-12-09

## Context
The agent needs language skills: greeting people, understanding a messy chat message, and asking good
follow-up questions. A large language model (such as Claude) does this well, but it needs an API key,
costs money per call, and gives slightly different answers each time, which makes testing harder.

## Decision
1. Build everything first in **mock mode**: simple, rule-based Python (keyword matching, fixed reply
   templates). No AI calls and no API keys.
2. Keep the "language parts" (understanding the message, writing replies) behind one small interface,
   so they can be swapped out.
3. Later, add **live mode**, which calls the Claude API for those language parts only. One setting
   (`MODE = "mock"` or `"live"`) switches between the two.
4. Routing rules, shift lookup, round-robin, fallback timers and ticket creation stay as plain Python
   in both modes, because they must be predictable and auditable.

## Consequences
- ✅ Anyone can clone and run the project for free, with no keys or secrets.
- ✅ Evals give the same result every run in mock mode, so they're a reliable baseline.
- ✅ Live mode can be compared directly against the mock baseline on the same test pings.
- ⚠️ Mock mode will misunderstand unusual wording. That's expected, and it shows why live mode exists.
