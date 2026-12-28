"""Clean maps and rounds for the study, from the saved GRID tables (see PLAN-YEARS.md, "Data").

WAREHOUSE holds the Parquet tables of the win-probability work, RAW its folder of raw answers, which is only
read for ult orbs. Neither may be committed: GRID data, player names.
"""
from __future__ import annotations

import gzip
import json
import pathlib
import re

import numpy as np
import pandas as pd

ROLES = {
    "duelist": "jett phoenix raze reyna yoru neon iso waylay",
    "controller": "brimstone omen viper astra harbor clove miks",
    "sentinel": "sage cypher killjoy chamber deadlock vyse veto",
    "initiator": "sova breach skye kayo fade gekko tejo",
}
ROLE = {agent: role for role, names in ROLES.items() for agent in names.split()}
NOT_REAL = re.compile(r"show ?match|all[- ]?star|\btest\b|grid-test|sandbox", re.I)


def held_back(series_id: str) -> bool:
    """30% of series, by a hash of the id. The same series always lands on the same side."""
    return int(pd.util.hash_array(np.array([series_id], dtype=object))[0] % 10) < 3


def legal(high: pd.Series, low: pd.Series) -> pd.Series:
    return ((high == 13) & (low <= 11)) | ((high > 13) & (high - low == 2))


def orbs(raw: pathlib.Path, series_ids: list[str]) -> pd.DataFrame:
    """Orbs taken per team per round. Only series where GRID recorded at least one orb."""
    rows = []
    for sid in series_ids:
        path = raw / f"{sid}.json.gz"
        text = gzip.open(path, "rt").read() if path.exists() else ""
        if "captureUltimateOrb" not in text:
            continue
        for game in json.loads(text)["games"]:
            for seg in game["segments"]:
                for t in seg["teams"]:
                    n = sum(o["completionCount"] for o in t["objectives"] or [] if o["type"] == "captureUltimateOrb")
                    rows.append((game["id"], seg["sequenceNumber"], t["id"], n))
    return pd.DataFrame(rows, columns=["game_id", "round_no", "team_id", "orbs"])


def load(warehouse: pathlib.Path, raw: pathlib.Path, years: list[int]) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """(maps, rounds, counts). Teams are a and b, in GRID's order."""
    read = lambda name: pd.read_parquet(warehouse / f"{name}.parquet")
    s, g, r = read("series"), read("games"), read("rounds")
    s["year"] = s.start_time_scheduled.dt.year
    s = s[s.year.isin(years)]
    g = g.merge(s[["series_id", "year", "tier", "tournament"]], on="series_id")
    counts = {"maps_listed": len(g)}
    g = g[g.finished & ~g.tournament.str.contains(NOT_REAL)]
    high, low = g[["score_a", "score_b"]].max(axis=1), g[["score_a", "score_b"]].min(axis=1)
    g = g[legal(high, low) & (g.winner_id == np.where(g.score_a > g.score_b, g.team_a_id, g.team_b_id))]

    r = r[r.game_id.isin(g.game_id)].drop(columns=["series_id", "start_time_scheduled", "game_no"])
    r = r[r.winner_id.notna()].sort_values(["game_id", "round_no"])
    r["a_won"] = (r.winner_id == r.team_a_id).astype(int)
    r["a_att"] = r.side_a.str.startswith("att").astype(int)
    r["half"] = np.where(r.round_no <= 12, 1, np.where(r.round_no <= 24, 2, 3))
    r["half_round"] = r.round_no - (r.half - 1) * 12
    by = r.groupby("game_id")
    ok = pd.DataFrame({"won": by.a_won.sum(), "n": by.size(), "last": by.round_no.max(), "dup": by.round_no.nunique()})
    sides = r[r.half < 3].groupby(["game_id", "half"]).a_att.agg(["min", "max"]).unstack()
    one_side = (sides["min"] == sides["max"]).all(axis=1) & (sides["min"][1] != sides["min"][2])
    g = g.merge(ok, left_on="game_id", right_index=True)
    total = g.score_a + g.score_b
    g = g[(g.won == g.score_a) & (g.n == total) & (g["last"] == total) & (g["dup"] == total)]
    g = g[g.game_id.map(one_side).fillna(False).astype(bool)]

    p = read("game_players")
    p = p[p.game_id.isin(g.game_id)]
    p["agent"] = p.agent.str.replace("/", "", regex=False).str.lower().replace("unknown", None)
    unknown = set(p.agent.dropna()) - set(ROLE)
    if unknown:
        raise SystemExit(f"agents without a role: {unknown}")
    comp = p.dropna(subset=["agent"]).groupby(["game_id", "team_id"]).agent.agg(lambda x: " ".join(sorted(x)))
    comp = comp[comp.map(lambda c: len(c.split()) == 5 and len(set(c.split())) == 5)]
    for t in "ab":
        g[f"comp_{t}"] = comp.reindex(pd.MultiIndex.from_arrays([g.game_id, g[f"team_{t}_id"]])).to_numpy()
    g = g.dropna(subset=["comp_a", "comp_b"])
    pattern = r.groupby("game_id").a_won.agg(tuple)
    g["pattern"] = g.game_id.map(pattern)
    g = g.drop_duplicates(["series_id", "map", "pattern"]).drop(columns=["pattern", "won", "n", "last", "dup"])
    counts["maps_kept"] = len(g)
    g["held"] = g.series_id.map(held_back)
    g["share"] = g.score_a / (g.score_a + g.score_b)

    r = r[r.game_id.isin(g.game_id)].merge(g[["game_id", "series_id", "map", "patch", "year", "tier", "held"]], on="game_id")
    ps = read("player_round_stats")
    ps = ps[ps.game_id.isin(g.game_id)]
    ps["alive"] = ps.survived.map({True: 1.0, False: 0.0}).astype(float)
    alive = ps.groupby(["game_id", "round_no", "team_id"]).alive.agg(["sum", "count"])
    alive = alive["sum"].where(alive["count"] == 5)
    o = orbs(raw, sorted(g.series_id.unique())).set_index(["game_id", "round_no", "team_id"]).orbs
    o = o[~o.index.duplicated()]
    for t in "ab":
        key = pd.MultiIndex.from_arrays([r.game_id, r.round_no, r[f"team_{t}_id"]])
        r[f"alive_{t}"], r[f"orbs_{t}"] = alive.reindex(key).to_numpy(), o.reindex(key).to_numpy()
    r["a_first"] = np.where(r.first_kill_team_id.isna(), np.nan, (r.first_kill_team_id == r.team_a_id) * 1.0)
    # planting side is the attacker; anything else is a record error and left blank
    att_plants, def_plants = np.where(r.a_att == 1, r.plants_a, r.plants_b), np.where(r.a_att == 1, r.plants_b, r.plants_a)
    r["planted"] = np.where(def_plants > 0, np.nan, np.minimum(att_plants, 1))
    return g.reset_index(drop=True), r.sort_values(["game_id", "round_no"]).reset_index(drop=True), counts
