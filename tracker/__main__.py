"""Command line: python -m tracker <command>

  collect   list recent VCT series and store finished ones (comps, maps, round results)
  live      poll live series for buy types and ult usage until none are live
  checkpoint  copy the database to another file, safe while "live" is running
  analyze   rebuild site/data.json from the database
  floor     compare what the database holds with saved copies of data.json. Exit 3 if so much is
            missing that the database itself must be gone, 4 if some live records are missing
  sample    fill a separate database with made-up data to preview the dashboard
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys

from . import analyze, db


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="tracker", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--db", help="database path (default data/tracker.db or $TRACKER_DB)")
    sub = p.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("collect")
    c.add_argument("--days", type=int, default=14, help="look back this many days (default 14)")
    c.add_argument("--since", help="ISO date to backfill from, e.g. 2026-01-01")

    lv = sub.add_parser("live")
    lv.add_argument("--minutes", type=float, default=325, help="time budget (default 325)")
    lv.add_argument("--soft-minutes", type=float,
                    help="after this long, stop as soon as no map is being played (default: same as --minutes)")
    lv.add_argument("--wait", type=float, default=180,
                    help="wait for series scheduled in the next N minutes (default 180)")
    lv.add_argument("--series", nargs="*", help="poll these series ids only (e.g. the sandbox loop feed)")

    cp = sub.add_parser("checkpoint")
    cp.add_argument("out", help="file to write the copy to")

    sub.add_parser("analyze")

    fl = sub.add_parser("floor")
    fl.add_argument("snapshot", help="a saved data.json that can be weeks old, e.g. backup/stats.json")
    fl.add_argument("--site", help="the data.json the site shows now; live records may not be fewer than in it")

    s = sub.add_parser("sample")
    s.add_argument("--seed", type=int, default=7)

    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    if args.cmd == "sample":
        from . import sample
        conn = db.connect(args.db or os.path.join("data", "sample.db"))
        sample.fill(conn, args.seed)
        counts = analyze.build(conn)
        analyze.mark_sample()
        print(json.dumps(counts))
        return 0

    conn = db.connect(args.db)
    if args.cmd == "analyze":
        print(json.dumps(analyze.build(conn)))
        return 0

    if args.cmd == "floor":
        now, missing, replaced = analyze.counts(conn), [], False
        for name, path, live in (("monthly snapshot", args.snapshot, False), ("live site", args.site, True)):
            if path:
                less, gone = analyze.below_floor(now, analyze.read_floor(path), live)
                missing += [f"{m} in the {name}" for m in less]
                replaced = replaced or gone
        print(json.dumps({"counts": now, "missing": missing, "replaced": replaced}))
        return 3 if replaced else 4 if missing else 0

    if args.cmd == "checkpoint":
        db.checkpoint(conn, args.out)
        return 0

    from .grid import GridClient
    if args.cmd == "collect":
        from .collect import collect
        print(json.dumps(collect(GridClient(), conn, days=args.days, since=args.since)))
    elif args.cmd == "live":
        from . import live
        print(json.dumps(live.watch(GridClient(timeout=live.TIMEOUT), conn, budget_minutes=args.minutes,
                                    soft_minutes=args.soft_minutes, series_ids=args.series,
                                    wait_minutes=args.wait)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
