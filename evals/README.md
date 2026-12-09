# evals/

*Placeholder. Arrives in session 4.*

"Evals" are automatic tests that grade the agent. A script will feed each of the 20 messages in
`data/test_pings.csv` to the agent and compare its answers with the expected ones written in that file:

- Did it pick the right resolver team?
- Did it work out the right priority (P1-P4)?
- Did it ask for more detail when the message was too vague, instead of guessing?
- Did the fallback alert the dispatcher and then the team lead when nobody acknowledged?

The output is a simple scorecard, e.g. "18 / 20 routed correctly".
