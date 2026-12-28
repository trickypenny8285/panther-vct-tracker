"""Turn the raw series records into three tables: rounds, team_maps and players.

    python -m study.build RAW_DIR TABLES_DIR

Kept rules: finished maps from real matches whose record fits the rules of the game (the tracker's
own checks in tracker/analyze.py) and where all ten agents are known.
"""
from __future__ import annotations

import collections
import gzip
import hashlib
import json
import pathlib
import re
import sys

import pandas as pd

from tracker.analyze import _complete, side_of
from tracker.collect import comp_of, excluded, region_of

HOLDOUT_PERCENT = 30

WEAPONS = {
    "op": {"operator"},
    "rifle": {"vandal", "phantom"},
    "cheap_long": {"bulldog", "guardian", "marshal", "outlaw", "ares", "odin"},
    "smg_shotgun": {"spectre", "stinger", "bucky", "judge"},
    "sidearm": {"classic", "shorty", "frenzy", "ghost", "sheriff", "bandit"},
}
KIND = {w: k for k, names in WEAPONS.items() for w in names}


def held_back(series_id: str) -> bool:
    return int(hashlib.md5(f"round-study:{series_id}".encode()).hexdigest(), 16) % 100 < HOLDOUT_PERCENT


def tier_of(event: str) -> str:
    if re.search(r"game changers", event, re.I):
        return "Game Changers"
    if re.search(r"^VCT |Masters - |^Champions - ", event):
        return "Tier 1"
    return "Tier 2"


def seconds(text: str | None) -> float | None:
    m = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:([\d.]+)S)?", text or "")
    return sum(float(x or 0) * k for x, k in zip(m.groups(), (3600, 60, 1))) if m else None


def did(objectives: list[dict], kind: str) -> int:
    return sum(o["completionCount"] for o in objectives if o["type"] == kind)


def fits_rules(game: dict) -> bool:
    teams = [{"team_id": t["id"], "won": int(bool(t["won"])), "score": t["score"]} for t in game["teams"]]
    rounds = [{"team_id": t["id"], "won": int(bool(t["won"])), "side": t["side"], "round_no": s["sequenceNumber"]}
              for s in played(game) for t in s["teams"]]
    return _complete(teams, rounds)


def played(game: dict) -> list[dict]:
    return sorted((s for s in game["segments"] if s["type"] == "round" and any(t["won"] for t in s["teams"])),
                  key=lambda s: s["sequenceNumber"])


def round_row(seg: dict, agent: dict[str, str]) -> dict:
    row = {"round": seg["sequenceNumber"], "seconds": seconds(seg.get("duration"))}
    for t in seg["teams"]:
        s = "a" if side_of(t["side"]) == "atk" else "d"
        row[f"{s}_team"] = t["id"]
        row[f"{s}_won"] = int(bool(t["won"]))
        if t["won"]:
            row["how"] = t.get("winType")
        row[f"{s}_fk"] = int(bool(t["firstKill"]))
        row[f"{s}_fk_agent"] = next((agent.get(p["id"]) for p in t["players"] if p["firstKill"]), None)
        row[f"{s}_kills"], row[f"{s}_deaths"] = t["kills"], t["deaths"]
        # GRID sometimes lists a substitute or coach too. They have no agent and never die.
        alive = [p.get("alive") for p in t["players"] if agent.get(p["id"])]
        row[f"{s}_alive"] = sum(map(bool, alive)) if len(alive) == 5 and None not in alive else None
        row[f"{s}_damage"] = t.get("damageDealt")
        row[f"{s}_orbs"] = did(t["objectives"], "captureUltimateOrb")
        kinds = collections.Counter()
        for w in t["weaponKills"]:
            kinds[KIND.get(w["weaponName"].lower(), "other")] += w["count"]
        for k in [*WEAPONS, "other"]:
            row[f"{s}_{k}"] = kinds[k]
        if s == "a":
            row["plant"] = int(did(t["objectives"], "plantBomb") + did(t["objectives"], "explodeBomb") > 0)
        else:
            row["defuse"] = int(did(t["objectives"], "defuseBomb") > 0)
    # About 1 round in 5,000 ends with the spike going off or defused but has no plant on record.
    if row["defuse"] or row.get("how") in ("bombExploded", "bombDefused"):
        row["plant"] = 1
    return row


def build(raw: pathlib.Path):
    info = {n["id"]: n for n in json.loads((raw / "list.json").read_text())}
    rounds, team_maps, players = [], [], []
    skipped, unknown = collections.Counter(), collections.Counter()
    for f in sorted((raw / "series").glob("*.json.gz")):
        s = json.loads(gzip.decompress(f.read_bytes()))
        sid = f.name.split(".")[0]
        event = (info[sid].get("tournament") or {}).get("name") or ""
        if not s or not s["finished"]:
            skipped["series without a finished record"] += 1
            continue
        if excluded(event):
            skipped["test or showmatch series"] += 1
            continue
        seen = set()
        for g in s["games"]:
            if not g["finished"] or not g["map"]:
                skipped["unfinished maps"] += 1
                continue
            if not fits_rules(g):
                skipped["maps with a broken record"] += 1
                continue
            copy = (g["map"]["name"], tuple((r["sequenceNumber"], tuple((t["id"], bool(t["won"])) for t in r["teams"]))
                                            for r in played(g)))
            if copy in seen:
                skipped["maps listed twice"] += 1
                continue
            seen.add(copy)
            agent = {p["id"]: ((p.get("character") or {}).get("name") or "").title() or None
                     for t in g["teams"] for p in t["players"]}
            comps = {t["id"]: comp_of([agent[p["id"]] for p in t["players"]]) for t in g["teams"]}
            if None in comps.values():
                skipped["maps without ten known agents"] += 1
                continue
            base = {"series": sid, "game": g["id"], "seq": g["sequenceNumber"], "date": info[sid]["startTimeScheduled"][:10],
                    "event": event, "tier": tier_of(event), "region": region_of(event), "map": g["map"]["name"].title(),
                    "patch": (g["titleVersion"] or {}).get("name"), "holdout": held_back(sid)}
            rows = [round_row(r, agent) for r in played(g)]
            for number, r in enumerate(rows, 1):
                r["round"] = number  # one map skips a number, though its score adds up
            rounds += [{**base, **r} for r in rows]
            for t in g["teams"]:
                for r in played(g):
                    for x in r["teams"]:
                        for w in x["weaponKills"]:
                            if w["weaponName"].lower() not in KIND:
                                unknown[w["weaponName"]] += w["count"]
                other = next(o for o in g["teams"] if o is not t)
                first = [r for r in rows if r["round"] <= 12]
                won = lambda rs: sum(r["a_won"] if r["a_team"] == t["id"] else r["d_won"] for r in rs)
                team_maps.append({**base, "team": t["id"], "name": t["name"], "opp": other["id"], "won": int(t["won"]),
                                  "score": t["score"], "opp_score": other["score"], "comp": comps[t["id"]],
                                  "opp_comp": comps[other["id"]], "half_score": won(first),
                                  "first_side": "atk" if rows[0]["a_team"] == t["id"] else "def"})
                for p in t["players"]:
                    if not agent[p["id"]]:
                        continue
                    mine = [q for r in played(g) for x in r["teams"] for q in x["players"] if q["id"] == p["id"]]
                    players.append({**base, "team": t["id"], "player": p["id"], "agent": agent[p["id"]],
                                    "rounds": len(mine), "kills": sum(q["kills"] for q in mine),
                                    "deaths": sum(q["deaths"] for q in mine), "fk": sum(q["firstKill"] for q in mine),
                                    "assists": sum(q["killAssistsGiven"] for q in mine),
                                    "plants": sum(did(q["objectives"], "plantBomb") for q in mine)})
    return pd.DataFrame(rounds), pd.DataFrame(team_maps), pd.DataFrame(players), skipped, unknown


def main() -> None:
    raw, out = map(pathlib.Path, sys.argv[1:3])
    out.mkdir(parents=True, exist_ok=True)
    rounds, team_maps, players, skipped, unknown = build(raw)
    for name, table in (("rounds", rounds), ("team_maps", team_maps), ("players", players)):
        table.to_csv(out / f"{name}.csv.gz", index=False)
    summary = {"series": rounds["series"].nunique(), "maps": rounds["game"].nunique(), "rounds": len(rounds),
               "held_back_maps": rounds[rounds.holdout]["game"].nunique(), "first": rounds["date"].min(),
               "last": rounds["date"].max(), "left_out": dict(skipped), "other_kill_sources": dict(unknown.most_common(30))}
    (out / "summary.json").write_text(json.dumps(summary, indent=1))
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
