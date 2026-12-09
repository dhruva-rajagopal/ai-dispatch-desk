# src/agents/

*Placeholder. Code arrives in sessions 2 and 3.*

This folder will hold the "agents", small Python programs that each do one job on the dispatch desk:

- **Intake agent:** replies within 60 seconds, then asks for whatever is missing (name, site/country,
  application, issue, how many users are affected, urgency).
- **Routing agent:** looks up the application in `data/knowledge_base.csv` to pick the resolver team.
- **Assignment agent:** checks `data/roster.csv` for who is on shift now and assigns round-robin.
- **Fallback agent:** if nobody acknowledges in 3 minutes, alerts the human dispatcher; 5 minutes after
  that, alerts the shift team lead.

Everything runs in **mock mode** (simple rules, no AI calls) until a later **live mode** is switched on.
