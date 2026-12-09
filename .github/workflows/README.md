# .github/workflows/

GitHub reads the `.yml` files in this folder and runs them automatically on its own machines
("GitHub-hosted runners"). They use only Python's standard library: no secrets, no API keys.

| Workflow | File | When it runs | What it does |
|---|---|---|---|
| **CI** | `ci.yml` | Every push and pull request | Runs all evals (**the run fails if any test fails**), runs the simulated fortnight, posts the KPI table and scorecards on the run's Summary page, warns if the committed report or demo page is out of date, and uploads `reports/` + the demo page as a downloadable artifact. Drives the badge on the README. |
| **Daily demo run - 20 synthetic pings** | `demo-run.yml` | Every day at 03:00 UTC (08:30 IST), plus a **Run workflow** button on the Actions tab | Runs the same simulation and posts the report. The data is fixed, so the numbers stay the same; the point is daily proof that the project still runs from scratch. GitHub pauses scheduled runs after 60 days without commits; the button always works. |

Where to look on GitHub: **Actions** tab → click a run → **Summary** (the report is at the bottom,
the artifact zip under *Artifacts*).
