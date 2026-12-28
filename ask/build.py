"""Pack GRID's raw 2026 records into the one private data file the question page reads.

    python -m ask.build RAW_DIR OUT_DIR

RAW_DIR is the folder made by `python -m study.fetch` (list.json and series/*.json.gz). OUT_DIR gets
data.json. That file is round-by-round GRID data with team and player names, so it must never be
committed here or put on the public site.

A map counts only if it passes the same checks as the public site (tracker/analyze.py).
"""
from __future__ import annotations

import collections
import gzip
import json
import pathlib
import re
import sys

from tracker.analyze import _complete, side_of
from tracker.collect import comp_of, excluded, region_of

HOW = {"opponentEliminated": "e", "bombDefused": "d", "bombExploded": "x", "timeExpired": "t"}


def tier_of(event: str) -> str:
    if re.search(r"game changers", event, re.I):
        return "Game Changers"
    return "Tier 1" if re.search(r"^VCT |Masters - |^Champions - ", event) else "Tier 2"


def done(objectives: list[dict], *kinds: str) -> int:
    return sum(o["completionCount"] for o in objectives if o["type"] in kinds)


def played(game: dict) -> list[dict]:
    return sorted((s for s in game["segments"] if s["type"] == "round" and any(t["won"] for t in s["teams"])),
                  key=lambda s: s["sequenceNumber"])


def fits_rules(game: dict) -> bool:
    teams = [{"team_id": t["id"], "won": int(bool(t["won"])), "score": t["score"]} for t in game["teams"]]
    rounds = [{"team_id": t["id"], "won": int(bool(t["won"])), "side": t["side"], "round_no": s["sequenceNumber"]}
              for s in played(game) for t in s["teams"]]
    return _complete(teams, rounds)


def clean(name: str) -> str:
    return re.sub(r"\s*\(\d+\)$", "", name.strip())


class Index:
    """Gives each value a small number, in order of first use."""

    def __init__(self):
        self.at, self.values = {}, []

    def __call__(self, key, value=None):
        if key not in self.at:
            self.at[key] = len(self.values)
            self.values.append(value)
        self.values[self.at[key]] = key if value is None else value
        return self.at[key]


def names_of(listed_teams: dict) -> list[list[str]]:
    """Every name each team used, the latest first."""
    return [list(reversed(names)) for names in listed_teams.values()]


def survivors(team: dict, agents: dict) -> str:
    """Players of this team still alive at the end of the round, or '-' if the record isn't clear."""
    alive = [p.get("alive") for p in team["players"] if agents.get(p["id"])]
    return str(sum(alive)) if len(alive) == 5 and None not in alive else "-"


def build(raw: pathlib.Path) -> dict:
    listed = sorted(json.loads((raw / "list.json").read_text()), key=lambda n: (n["startTimeScheduled"], n["id"]))
    teams, players, events, agents_ix = Index(), Index(), Index(), Index()
    left_out, names_used = collections.Counter(), collections.defaultdict(list)
    maps, series, player_rows = [], [], []
    col = collections.defaultdict(list)
    for node in listed:
        path = raw / "series" / f"{node['id']}.json.gz"
        s = json.loads(gzip.decompress(path.read_bytes())) if path.exists() else None
        event = (node.get("tournament") or {}).get("name") or ""
        if excluded(event):
            continue
        if not s or not s["finished"]:
            left_out["series without a finished record"] += 1
            continue
        date, ev = node["startTimeScheduled"][:10], events(event, [event, region_of(event), tier_of(event)])
        at = len(series)
        pair = [teams(t["id"], clean(t["name"])) for t in s["teams"]]
        for t, i in zip(s["teams"], pair):
            name = clean(t["name"])
            names_used[i] = [x for x in names_used[i] if x != name] + [name]
        # Who won each map in order, kept only if it adds up to the series score.
        order = [next((i for i, t in enumerate(s["teams"]) for g in game["teams"] if g["id"] == t["id"] and g["won"]), None)
                 for game in sorted(s["games"], key=lambda g: g["sequenceNumber"]) if game["finished"]]
        ok = len(s["teams"]) == 2 and [order.count(0), order.count(1)] == [t["score"] for t in s["teams"]]
        series.append([ev, date, *(pair if len(pair) == 2 else [-1, -1]), s["format"] or "",
                       "".join(map(str, order)) if ok else ""])
        seen = set()
        for g in sorted(s["games"], key=lambda g: g["sequenceNumber"]):
            if not g["finished"] or not g["map"]:
                left_out["unfinished maps"] += 1
                continue
            if not fits_rules(g):
                left_out["maps with a broken record"] += 1
                continue
            rounds = played(g)
            copy = (g["map"]["name"], tuple((r["sequenceNumber"], tuple((t["id"], bool(t["won"])) for t in r["teams"]))
                                            for r in rounds))
            if copy in seen:
                left_out["maps listed twice"] += 1
                continue
            seen.add(copy)
            agent = {p["id"]: ((p.get("character") or {}).get("name") or "").title() or None
                     for t in g["teams"] for p in t["players"]}
            comps = [comp_of([agent[p["id"]] for p in t["players"]]) for t in g["teams"]]
            if None in comps:
                left_out["maps without ten known agents"] += 1
                continue
            ids = [t["id"] for t in g["teams"]]
            maps.append([at, g["map"]["name"].title(), (g.get("titleVersion") or {}).get("name") or "", len(rounds),
                         *(teams(t["id"], clean(t["name"])) for t in g["teams"]),
                         *([agents_ix(a) for a in c.split(",")] for c in comps)])
            tally = collections.defaultdict(lambda: [0] * 6)
            for r in rounds:
                by = {side_of(t["side"]): t for t in r["teams"]}
                a, d = by["atk"], by["def"]
                how = HOW.get((a if a["won"] else d).get("winType"), "-")
                defused = done(d["objectives"], "defuseBomb") > 0
                # About 1 round in 5,000 ends with the spike going off or defused but no plant on record.
                plant = done(a["objectives"], "plantBomb", "explodeBomb") > 0 or defused or how in "dx"
                col["atk"].append(str(ids.index(a["id"])))
                col["won"].append("a" if a["won"] else "d")
                col["first"].append("a" if a["firstKill"] else "d" if d["firstKill"] else "-")
                col["plant"].append("1" if plant else "0")
                col["how"].append(how)
                col["alive_a"].append(survivors(a, agent))
                col["alive_d"].append(survivors(d, agent))
                for x, t in (("a", a), ("d", d)):
                    for p in t["players"]:
                        if agent.get(p["id"]):
                            row = tally[ids.index(t["id"]), p["id"], x]
                            for i, v in enumerate((1, p["kills"], p["deaths"], p["killAssistsGiven"], int(bool(p["firstKill"])))):
                                row[i] += v
            names = {p["id"]: p["name"] for t in g["teams"] for p in t["players"]}
            for (t, pid, x), row in sorted(tally.items()):
                player_rows.append([len(maps) - 1, t, players(pid, names[pid]), agents_ix(agent[pid]), "ad".index(x), *row[:5]])
    return {"from": listed[0]["startTimeScheduled"][:10] if not series else min(s[1] for s in series),
            "to": max(s[1] for s in series), "left_out": dict(left_out), "events": events.values,
            "teams": names_of({i: names_used[i] or [n] for i, n in enumerate(teams.values)}), "players": players.values, "agents": agents_ix.values, "series": series, "maps": maps,
            "rounds": {k: "".join(v) for k, v in col.items()}, "player_rows": player_rows}


def main() -> None:
    raw, out = map(pathlib.Path, sys.argv[1:3])
    out.mkdir(parents=True, exist_ok=True)
    data = build(raw)
    lines = []
    for k, v in data.items():  # one record per line keeps the file readable
        if isinstance(v, list):
            lines.append(f"{json.dumps(k)}:[\n" + ",\n".join(json.dumps(x, ensure_ascii=False, separators=(",", ":")) for x in v) + "]")
        else:
            lines.append(f"{json.dumps(k)}:{json.dumps(v, ensure_ascii=False)}")
    (out / "data.json").write_text("{" + ",\n".join(lines) + "}", encoding="utf-8")
    print(json.dumps({"series": len({m[0] for m in data["maps"]}), "maps": len(data["maps"]),
                      "rounds": len(data["rounds"]["won"]), "left_out": data["left_out"], "to": data["to"]}, indent=1))


if __name__ == "__main__":
    main()
