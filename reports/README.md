# reports/

Generated reports. **Don't edit these by hand**: re-run the command that produces them.

| File | Made by | What it shows |
|---|---|---|
| `run_summary.md` | `python3 -m src.simulate_day` | All 20 test pings run through the whole desk on a simulated clock: KPI table (first reply, % auto-assigned, % escalated, misroutes, time to acknowledgement), who got each ticket, and the intake scorecards (dev and holdout). |

Timings in the report are rounded, so re-running it only changes the file when the results really change.
