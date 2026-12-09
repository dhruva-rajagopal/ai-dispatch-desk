# docs/adr/: Architecture Decision Records

An ADR is a short note that records **one** important decision: what we decided, why, and what it
costs us. Anyone reading the project later can see *why* it looks the way it does.

Files are numbered in order: `0001-...md`, `0002-...md`, and so on.

| # | Decision |
|---|---|
| [0001](0001-mock-mode-first.md) | Build in mock mode first; add live mode (Claude API) behind a setting |
| [0002](0002-ask-dont-guess.md) | When unsure, the agent asks instead of guessing |
| [0003](0003-human-fallback-ladder.md) | Human fallback ladder: dispatcher after 3 minutes, team lead after 5 more |
