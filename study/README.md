# Round-winning study

What is linked to winning rounds in 2026 pro VALORANT. Start with [REPORT.md](REPORT.md).

It is separate from the site: nothing here is published by the tracker workflow. Raw GRID records and the tables made from them contain team and player ids, so they stay out of this repository. Only totals are committed.

```sh
pip install numpy pandas scipy matplotlib
export GRID_API_KEY=...                       # your own shell only
python -m study.fetch RAW                     # about 45 minutes at a quarter of GRID's limit
python -m study.build RAW TABLES              # rounds, team_maps, players
python -m study.checks TABLES                 # stops if the tables break the rules of the game
python -m study.explore TABLES                # every question, exploring part only
python -m study.claims TABLES --final         # the written-down findings on the held-back part
python -m study.results TABLES                # results.json: all maps together, totals only
python -m study.report                        # REPORT.md and charts, from results.json
python -m unittest tests.test_study
```

| File | What it does |
|---|---|
| `PLAN.md` | The plan, committed before any result was seen, and every change since |
| `claims.py` | The 30 findings with their direction, and the rule for "held up" |
| `questions.py` | One function per question |
| `stats.py` | Team strength, regression with errors clustered by series, shrinkage, Holm correction |

To repeat it on another year, fetch with `--since` and `--until`. The held-back split depends only on the series id.
