"""Download GRID's final record of every 2026 VALORANT series, once, into a folder of small files.

One Series State request per series, held to 45 a minute by default: a quarter of GRID's
Open Access limit, so the live tracker and other jobs keep the rest. Safe to stop and restart;
series already saved are skipped. The raw files must stay private (GRID data, player names):
keep them out of this repository.

    GRID_API_KEY=... python -m study.fetch RAW_DIR
"""
from __future__ import annotations

import argparse
import gzip
import json
import os
import pathlib
import time
import urllib.error
import urllib.request

BASE = "https://api-op.grid.gg/"
CENTRAL, STATE = BASE + "central-data/graphql", BASE + "live-data-feed/series-state/graphql"

LIST = """query($from: String!, $to: String!, $after: Cursor) {
  allSeries(filter: {titleId: "6", startTimeScheduled: {gte: $from, lte: $to}}
            orderBy: StartTimeScheduled orderDirection: ASC first: 50 after: $after) {
    pageInfo { hasNextPage endCursor }
    edges { node { id startTimeScheduled tournament { id name } teams { baseInfo { id name } } } } } }"""

SERIES = """query($id: ID!) { seriesState(id: $id) {
  id valid started finished format startedAt
  teams { id name won score }
  games { id sequenceNumber started finished %(new)s map { name } titleVersion { name }
    teams { id name side won score players { id name character { name } } }
    segments { sequenceNumber type started finished startedAt %(new)s
      teams { id side won kills deaths firstKill
        weaponKills { weaponName count } objectives { type completionCount completedFirst }
        ... on SegmentTeamStateValorant { winType damageDealt headshots }
        players { id kills deaths firstKill killAssistsGiven
          weaponKills { weaponName count } objectives { type completionCount }
          ... on SegmentPlayerStateValorant { alive damageDealt headshots } } } } } } }"""


class Client:
    def __init__(self, per_minute: float):
        self.gap, self.next = 60 / per_minute, 0.0

    def post(self, url: str, query: str, variables: dict) -> dict:
        for attempt in range(8):
            time.sleep(max(0, self.next - time.monotonic()))
            self.next = time.monotonic() + self.gap
            req = urllib.request.Request(
                url, json.dumps({"query": query, "variables": variables}).encode(),
                {"Content-Type": "application/json", "x-api-key": os.environ["GRID_API_KEY"]})
            try:
                with urllib.request.urlopen(req, timeout=90) as r:
                    res = json.load(r)
            except urllib.error.HTTPError as e:
                res = {"errors": [{"message": f"HTTP {e.code}"}]}
            except (OSError, ValueError) as e:
                res = {"errors": [{"message": f"network {type(e).__name__}"}]}
            if not res.get("errors"):
                return res.get("data") or {}
            message = json.dumps(res["errors"])
            if not any(w in message.lower() for w in ("rate", "http 429", "http 5", "network")):
                break
            wait = 30 * (attempt + 1)  # someone else may be using the same limit: back off
            print(f"backing off {wait}s: {message[:120]}", flush=True)
            time.sleep(wait)
        raise RuntimeError(message[:300])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("raw", type=pathlib.Path)
    ap.add_argument("--since", default="2026-01-01T00:00:00Z")
    ap.add_argument("--until", default=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    ap.add_argument("--per-minute", type=float, default=45)
    a = ap.parse_args()
    (a.raw / "series").mkdir(parents=True, exist_ok=True)

    listing = a.raw / "list.json"
    if not listing.exists():
        central, nodes, after = Client(10), [], None
        while True:
            page = central.post(CENTRAL, LIST, {"from": a.since, "to": a.until, "after": after})["allSeries"]
            nodes += [e["node"] for e in page["edges"]]
            if not page["pageInfo"]["hasNextPage"]:
                break
            after = page["pageInfo"]["endCursor"]
        listing.write_text(json.dumps(nodes))
    nodes = json.loads(listing.read_text())
    todo = [n["id"] for n in nodes if not (a.raw / "series" / f"{n['id']}.json.gz").exists()]
    print(f"{len(nodes)} listed, {len(todo)} to download", flush=True)

    client, failed = Client(a.per_minute), {}
    for i, sid in enumerate(todo, 1):
        try:
            try:
                data = client.post(STATE, SERIES % {"new": "duration"}, {"id": sid})
            except RuntimeError as e:
                if "only available" not in str(e):  # older records have no duration
                    raise
                data = client.post(STATE, SERIES % {"new": ""}, {"id": sid})
        except RuntimeError as e:
            failed[sid] = str(e)
            continue
        out = a.raw / "series" / f"{sid}.json.gz"
        tmp = out.with_suffix(".tmp")
        tmp.write_bytes(gzip.compress(json.dumps(data.get("seriesState")).encode()))
        tmp.replace(out)
        if i % 100 == 0:
            print(f"{i}/{len(todo)}, {len(failed)} failed", flush=True)
    (a.raw / "failed.json").write_text(json.dumps(failed, indent=1))
    print(f"done, {len(failed)} failed", list(failed.items())[:5], flush=True)


if __name__ == "__main__":
    main()
