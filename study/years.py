"""Test the claims of PLAN-YEARS.md year by year and patch by patch, and write study/years.json.

    python -m study.years WAREHOUSE RAW_DIR
"""
from __future__ import annotations

import argparse
import json
import math
import pathlib

import numpy as np
import pandas as pd
from scipy import stats

from .load import ROLE, load

MIN_ROUNDS, MIN_MAPS, MIN_SERIES, MAX_HALF_WIDTH, SAME = 300, 60, 20, 5.0, 2.0
EFFECTS = ["pistol_next", "opening", "plant_behind", "saving", "agents", "orbs"]
NO_EFFECTS = ["pistol_late", "momentum", "two_duelists", "two_controllers", "no_sentinel"]
MAP_LEVEL = {"two_duelists", "two_controllers", "no_sentinel", "agents"}


# ---------- statistics

def ols(y, x, cluster) -> tuple[np.ndarray, np.ndarray, int]:
    """Least squares with errors clustered by series: (coefficients, standard errors, clusters)."""
    y, x = np.asarray(y, float), np.asarray(x, float)
    bread = np.linalg.pinv(x.T @ x)
    beta = bread @ (x.T @ y)
    codes, names = pd.factorize(np.asarray(cluster))
    scores = np.zeros((len(names), x.shape[1]))
    np.add.at(scores, codes, x * (y - x @ beta)[:, None])
    g, n, k = len(names), len(y), np.linalg.matrix_rank(x)
    adjust = g / max(g - 1, 1) * (n - 1) / max(n - k, 1)
    return beta, np.sqrt(np.maximum(np.diag(bread @ (scores.T @ scores) @ bread) * adjust, 0)), g


def holm(p: dict[str, float]) -> dict[str, float]:
    out, worst = {}, 0.0
    for i, name in enumerate(sorted(p, key=p.get)):
        worst = max(worst, min(1.0, p[name] * (len(p) - i)))
        out[name] = worst
    return out


def spread(parts: list[dict]) -> dict | None:
    """Cochran's Q: do the estimates differ more than their errors allow?"""
    parts = [p for p in parts if p and p["se"] > 0]
    if len(parts) < 2:
        return None
    b, w = np.array([p["effect"] for p in parts]), np.array([p["se"] ** -2 for p in parts])
    mean = (b * w).sum() / w.sum()
    q, df = float((w * (b - mean) ** 2).sum()), len(b) - 1
    tau2 = max(0.0, (q - df) / (w.sum() - (w ** 2).sum() / w.sum()))
    return {"groups": len(b), "mean": mean, "q": q, "p": float(stats.chi2.sf(q, df)), "true_sd": math.sqrt(tau2)}


# ---------- team strength

def add_strength(g: pd.DataFrame) -> pd.DataFrame:
    """Expected share of rounds for team a, above one half, from a ridge model that never saw the series."""
    g = g.copy()
    g["gap"] = np.nan
    for _, part in g.groupby("year"):
        teams = pd.Index(pd.unique(part[["team_a_id", "team_b_id"]].to_numpy().ravel()))
        x = np.zeros((len(part), len(teams)))
        x[np.arange(len(part)), teams.get_indexer(part.team_a_id)] = 1
        x[np.arange(len(part)), teams.get_indexer(part.team_b_id)] -= 1
        y = part.share.to_numpy() - 0.5
        fold = pd.util.hash_array(("fold" + part.series_id).to_numpy(object)) % 10
        best = None
        for penalty in (1, 2, 4, 8, 16, 32):
            guess = np.zeros(len(part))
            for f in range(10):
                fit = fold != f
                a = x[fit].T @ x[fit] + penalty * np.eye(len(teams))
                guess[~fit] = x[~fit] @ np.linalg.solve(a, x[fit].T @ y[fit])
            loss = ((y - guess) ** 2).mean()
            if best is None or loss < best[0]:
                best = (loss, guess)
        g.loc[part.index, "gap"] = best[1]
    return g


# ---------- one table per claim: y (0-100), focus, controls, series, map, patch, year, held

def base(rows: pd.DataFrame, y, focus, side, gap, extra=()) -> pd.DataFrame:
    out = rows[["series_id", "game_id", "round_no", "map", "patch", "year", "tier", "held"]].copy()
    out["y"], out["focus"], out["side"], out["gap"] = np.asarray(y, float) * 100, focus, side, gap
    for i, e in enumerate(extra):
        out[f"x{i}"] = e
    return out.dropna(subset=["y", "focus", "side", "gap"])


def tables(g: pd.DataFrame, r: pd.DataFrame) -> dict[str, pd.DataFrame]:
    r = r.merge(g[["game_id", "gap"]], on="game_id")
    r["att_won"] = np.where(r.a_att == 1, r.a_won, 1 - r.a_won)
    r["att_gap"] = np.where(r.a_att == 1, r.gap, -r.gap)
    r["att_first"] = np.where(r.a_first.isna(), np.nan, np.where(r.a_att == 1, r.a_first, 1 - r.a_first))
    reg = r[r.half < 3]
    out = {}

    # seen from the team that won the pistol
    pistol = reg[reg.half_round == 1].set_index(["game_id", "half"]).a_won
    p = pistol.reindex(pd.MultiIndex.from_frame(reg[["game_id", "half"]])).to_numpy()
    team = np.where(p == 1, 1, -1)
    won = np.where(p == 1, reg.a_won, 1 - reg.a_won) - 0.5
    side = np.where(p == 1, reg.a_att, 1 - reg.a_att) - 0.5
    after = base(reg, won, 1.0, side, reg.gap * team)
    after["hr"] = reg.half_round
    after = after[~np.isnan(p)]
    out["pistol_next"] = after[after.hr.isin([2, 3])].drop(columns="hr")
    out["pistol_late"] = after[after.hr.between(5, 12)].drop(columns="hr")

    # seen from the attackers
    k = r[r.att_first.notna()]
    out["opening"] = base(k, k.att_won, k.att_first, 0.0, k.att_gap)
    k = r[(r.att_first == 0) & r.planted.notna()]
    out["plant_behind"] = base(k, k.att_won, k.planted, 0.0, k.att_gap)

    prev = reg.groupby(["game_id", "half"]).shift(1)
    last_a = prev.a_won.to_numpy()
    # seen from the team that lost the last round
    team = np.where(last_a == 0, 1, -1)
    k = base(reg, np.where(last_a == 0, reg.a_won, 1 - reg.a_won),
             np.where(last_a == 0, prev.alive_a, prev.alive_b),
             np.where(last_a == 0, reg.a_att, 1 - reg.a_att) - 0.5, reg.gap * team,
             [(reg.half_round == 2).astype(float), (reg.half_round == 3).astype(float)])
    out["saving"] = k[~np.isnan(last_a[reg.index.get_indexer(k.index)])]

    # seen from the team that won the last round
    grouped = reg.groupby(["game_id", "half"]).a_won
    two, three = grouped.shift(2).to_numpy(), grouped.shift(3).to_numpy()
    team = np.where(last_a == 1, 1, -1)
    k = base(reg, np.where(last_a == 1, reg.a_won, 1 - reg.a_won), ((two == last_a) & (three == last_a)) * 1.0,
             np.where(last_a == 1, reg.a_att, 1 - reg.a_att) - 0.5, reg.gap * team)
    out["momentum"] = k[reg.half_round.between(5, 12).reindex(k.index)]

    # seen from the team that took more orbs, over the next three rounds of the half
    parts = []
    for step in (1, 2, 3):
        before = reg.groupby(["game_id", "half"]).shift(step)
        diff = (before.orbs_a - before.orbs_b).to_numpy()
        team = np.sign(np.nan_to_num(diff))
        k = base(reg, np.where(team > 0, reg.a_won, 1 - reg.a_won) - 0.5, 1.0,
                 np.where(team > 0, reg.a_att, 1 - reg.a_att) - 0.5, reg.gap * team,
                 [np.where(team > 0, before.a_won, 1 - before.a_won) - 0.5])
        parts.append(k[team != 0])
    out["orbs"] = pd.concat(parts)

    # maps: round share of a, against what each team brought
    roles = {t: g[f"comp_{t}"].map(lambda c: pd.Series([ROLE[a] for a in c.split()]).value_counts().to_dict()) for t in "ab"}
    has = {
        "two_duelists": lambda c: c.get("duelist", 0) >= 2,
        "two_controllers": lambda c: c.get("controller", 0) >= 2,
        "no_sentinel": lambda c: c.get("sentinel", 0) == 0,
    }
    diffs = {name: roles["a"].map(f).astype(float) - roles["b"].map(f).astype(float) for name, f in has.items()}
    rows = g.assign(round_no=0)
    for name in has:
        out[name] = base(rows, g.share - 0.5, diffs[name], 0.0, g.gap, [diffs[o] for o in has if o != name])
    return out


def estimate(name: str, t: pd.DataFrame, within_map: bool = False) -> dict | None:
    """Effect in points for evenly rated teams, or None when the data can't give one."""
    map_level = name in MAP_LEVEL
    moved = t[t.focus != 0] if map_level else t
    n = len(moved.drop_duplicates(["game_id", "round_no"]))
    if n == 0 or t.series_id.nunique() < 3:
        return None
    constant = bool((t.focus == 1).all())
    controls = [t["gap"], t["side"]] + [t[c] for c in t if c.startswith("x")]
    if within_map:
        if constant:
            return None
        keep = pd.concat([t["y"], t["focus"], *controls], axis=1).astype(float)
        keep = keep - keep.groupby(t.game_id.to_numpy()).transform("mean")
        y, x = keep.iloc[:, 0], keep.iloc[:, 1:]
    else:
        # map effects, centred so that the constant means an average map. In map-level rows a and b are
        # interchangeable, so there is no map effect to allow for.
        dummies = [] if map_level else [pd.get_dummies(t["map"], drop_first=True, dtype=float)]
        dummies = [d - d.mean() for d in dummies]
        first = [t["focus"]] if constant or map_level else [t["focus"], pd.Series(1.0, t.index)]
        y, x = t["y"], pd.concat(first + controls + dummies, axis=1)
    beta, se, clusters = ols(y, x, t.series_id)
    if not np.isfinite(se[0]) or se[0] == 0:
        return None
    crit = stats.t.ppf(0.975, clusters - 1)
    out = {"effect": beta[0], "se": se[0], "low": beta[0] - crit * se[0], "high": beta[0] + crit * se[0],
           "p": float(2 * stats.t.sf(abs(beta[0] / se[0]), clusters - 1)),
           "n": n, "series": int(moved.series_id.nunique()), "unit": "maps" if map_level else "rounds"}
    if not constant and not map_level and set(t.focus.unique()) <= {0.0, 1.0}:
        out["rates"] = {k: [float(v.y.mean()), len(v)] for k, v in (("with", t[t.focus == 1]), ("without", t[t.focus == 0]))}
    return out


def enough(e: dict | None) -> bool:
    return bool(e) and e["n"] >= (MIN_MAPS if e["unit"] == "maps" else MIN_ROUNDS) \
        and e["series"] >= MIN_SERIES and (e["high"] - e["low"]) / 2 <= MAX_HALF_WIDTH


# ---------- agents by map

def agent_rows(g: pd.DataFrame) -> pd.DataFrame:
    """One row per agent that only one of the two teams played: that team's round share above expectation."""
    slope = ols(g.share - 0.5, g[["gap"]], g.series_id)[0][0]
    rest = (g.share - 0.5 - slope * g.gap) * 100
    rows = []
    for i, m, year, held, series, a, b, y in zip(g.game_id, g["map"], g.year, g.held, g.series_id, g.comp_a, g.comp_b, rest):
        a, b = set(a.split()), set(b.split())
        rows += [(i, m, year, held, series, x, y) for x in a - b] + [(i, m, year, held, series, x, -y) for x in b - a]
    return pd.DataFrame(rows, columns=["game_id", "map", "year", "held", "series_id", "agent", "y"])


def agent_claim(rows: pd.DataFrame) -> tuple[dict | None, list[dict]]:
    """Pick the 10 clearest agent-map cells on the exploring part, then score them on the held-back part."""
    cells = []
    for (m, a), c in rows[~rows.held].groupby(["map", "agent"]):
        if len(c) >= MIN_MAPS and c.series_id.nunique() >= MIN_SERIES:
            b, se, _ = ols(c.y, np.ones((len(c), 1)), c.series_id)
            cells.append({"map": m, "agent": a, "explore": b[0], "se": se[0], "maps": len(c)})
    cells = sorted(cells, key=lambda c: -abs(c["explore"] / c["se"]))[:10]
    held, parts = rows[rows.held], []
    for c in cells:
        h = held[(held["map"] == c["map"]) & (held.agent == c["agent"])]
        parts.append(h.assign(y=h.y * np.sign(c["explore"])))
        c["held_effect"], c["held_maps"] = float(h.y.mean()) if len(h) else None, len(h)
    if not parts:
        return None, []
    k = pd.concat(parts)
    if k.series_id.nunique() < 3:
        return None, cells
    b, se, clusters = ols(k.y, np.ones((len(k), 1)), k.series_id)
    crit = stats.t.ppf(0.975, clusters - 1)
    return {"effect": b[0], "se": se[0], "low": b[0] - crit * se[0], "high": b[0] + crit * se[0],
            "p": float(2 * stats.t.sf(abs(b[0] / se[0]), clusters - 1)), "n": int(k.game_id.nunique()),
            "series": int(k.series_id.nunique()), "unit": "maps"}, cells


# ---------- comebacks and habits

def coin_comeback(behind: int) -> float:
    """Chance for a team with this many rounds at half-time (of 12) when every round is a coin flip."""
    need, theirs = 13 - behind, behind + 1  # they have 12 - behind and need behind + 1
    direct = sum(math.comb(need - 1 + k, k) * 0.5 ** (need + k) for k in range(theirs - 1))  # 13-11 or better
    return 100 * (direct + math.comb(12, 12 - behind) * 0.5 ** 12 * 0.5)  # 12-12 goes to overtime


def comebacks(g: pd.DataFrame, r: pd.DataFrame) -> list[dict]:
    half = r[r.half == 1].groupby("game_id").a_won.sum()
    a = g.game_id.map(half)
    won = g.score_a > g.score_b
    out = []
    for behind in (3, 4, 5):
        k = pd.concat([won[a == behind], ~won[a == 12 - behind]])
        n, w = len(k), int(k.sum())
        if n >= MIN_MAPS:
            lo, hi = stats.binomtest(w, n).proportion_ci(method="wilson")
            out.append({"score": f"{behind}-{12 - behind}", "maps": n, "won": w, "rate": 100 * w / n, "low": 100 * lo,
                        "high": 100 * hi, "coin": coin_comeback(behind)})
    return out


def habits(g: pd.DataFrame, r: pd.DataFrame, rng: np.random.Generator) -> dict:
    """Per habit: agreement of odd and even maps, and the link with strength in the team's other series."""
    r = r.sort_values(["game_id", "round_no"])
    rows = []
    for t, sign in (("a", 1), ("b", 0)):
        won, att = (r.a_won == sign), (r.a_att == sign)
        first = r.a_first.where(r.a_first.isna(), (r.a_first == sign) * 1.0)
        w = won.astype(float)
        rows.append(pd.DataFrame({
            "team": r[f"team_{t}_id"], "game_id": r.game_id, "series_id": r.series_id,
            "opening kill rate": first, "win after the opening kill": w.where(first == 1),
            "win after losing it": w.where(first == 0), "plant rate": r.planted.where(att),
            "post-plant win rate": w.where(att & (r.planted == 1)), "retake win rate": w.where(~att & (r.planted == 1)),
            "pistol win rate": w.where(r.round_no.isin([1, 13]))}))
    k = pd.concat(rows)
    names = [c for c in k if c not in ("team", "game_id", "series_id")]
    order = k.drop_duplicates(["team", "game_id"]).groupby("team").cumcount() % 2
    odd = pd.Series(order.to_numpy(), pd.MultiIndex.from_frame(k.drop_duplicates(["team", "game_id"])[["team", "game_id"]]))
    k["odd"] = odd.reindex(pd.MultiIndex.from_frame(k[["team", "game_id"]])).to_numpy()
    k["part"] = pd.util.hash_array((k.team + ":" + k.series_id).to_numpy(object)) % 2
    maps = k.groupby("team").game_id.nunique()
    keep = maps[maps >= 10].index
    k = k[k.team.isin(keep)]
    slope = 1.0
    ga = pd.concat([pd.DataFrame({"team": g.team_a_id, "opp": g.team_b_id, "series_id": g.series_id, "s": g.share - 0.5}),
                    pd.DataFrame({"team": g.team_b_id, "opp": g.team_a_id, "series_id": g.series_id, "s": 0.5 - g.share})])
    ga["part"] = pd.util.hash_array((ga.team + ":" + ga.series_id).to_numpy(object)) % 2
    rating = ga.groupby("team").s.apply(lambda x: x.sum() / (len(x) + 4))
    ga["adj"] = ga.s + slope * ga.opp.map(rating)  # share allowing for the opponent
    strength = ga[ga.team.isin(keep)].groupby(["team", "part"]).adj.mean().unstack()
    out = {}
    for name in names:
        half = k.groupby(["team", "odd"])[name].mean().unstack()
        part = k.groupby(["team", "part"])[name].mean().unstack()
        both = part.join(strength, lsuffix="h", rsuffix="s").dropna()
        half = half.dropna()
        if len(both) < 30 or len(half) < 30:
            continue

        def link(b):
            return (np.corrcoef(b[:, 0], b[:, 3])[0, 1] + np.corrcoef(b[:, 1], b[:, 2])[0, 1]) / 2

        def same(h):
            return np.corrcoef(h[:, 0], h[:, 1])[0, 1]

        res = {"teams": len(both), "rounds": int(k[name].notna().sum())}
        for label, f, arr in (("repeat", same, half.to_numpy()), ("strength", link, both.to_numpy())):
            draws = [f(arr[rng.integers(0, len(arr), len(arr))]) for _ in range(1000)]
            res[label] = [float(f(arr)), *map(float, np.percentile(draws, [2.5, 97.5]))]
        out[name] = res
    return out


# ---------- verdicts

def verdict(name: str, held: dict | None, size: float, p_holm: float | None) -> str:
    if not enough(held):
        return "too few rounds"
    if name in NO_EFFECTS:
        if -SAME <= held["low"] and held["high"] <= SAME:
            return "holds"
        return "fails" if held["low"] > SAME or held["high"] < -SAME else "unclear"
    if held["effect"] > 0 and p_holm < 0.05:
        return "holds"
    return "unclear" if held["se"] > abs(size) / 2.8 else "fails"


def overall(verdicts: dict[int, str]) -> str:
    told = {y: v for y, v in verdicts.items() if v != "too few rounds"}
    if not told:
        return "too few rounds"
    if len(told) >= 2 and set(told.values()) == {"holds"}:
        return "holds in every year with enough data"
    missed = [str(y) for y, v in told.items() if v == "fails"]
    if missed:
        return "fails in " + " and ".join(missed)
    return "holds in the one year with enough data" if set(told.values()) == {"holds"} else "unclear"


def study(g: pd.DataFrame, r: pd.DataFrame) -> dict:
    g = add_strength(g)
    t, agents = tables(g, r), agent_rows(g)
    years, names = sorted(g.year.unique().tolist()), EFFECTS + NO_EFFECTS
    out = {"years": years, "claims": {n: {"years": {}} for n in names}, "agent_cells": {}, "data": {}}
    for y in years:
        gy = g[g.year == y]
        out["data"][y] = {"series": int(gy.series_id.nunique()), "maps": len(gy), "rounds": int((r.year == y).sum()),
                          "opening": int(r[r.year == y].a_first.notna().sum()), "orbs": int(r[r.year == y].orbs_a.notna().sum()),
                          "held_series": int(gy[gy.held].series_id.nunique())}
    for name in names:
        c = out["claims"][name]
        if name == "agents":
            c["pooled"] = None
            for y in years:
                held, out["agent_cells"][y] = agent_claim(agents[agents.year == y])
                c["years"][y] = {"all": held, "explore": None, "held": held}
            found = [v["held"] for v in c["years"].values() if v["held"]]
            c["pooled"] = {"effect": spread(found)["mean"]} if len(found) > 1 else (found or [None])[0]
            c["patches"], c["patch_spread"] = {}, None
        else:
            c["pooled"] = estimate(name, t[name])
            for y in years:
                k = t[name][t[name].year == y]
                c["years"][y] = {"all": estimate(name, k), "explore": estimate(name, k[~k.held]), "held": estimate(name, k[k.held])}
            patches = {p: estimate(name, k) for p, k in t[name].dropna(subset=["patch"]).groupby("patch")}
            c["patches"] = {p: e for p, e in patches.items() if enough(e)}
            c["patch_spread"] = spread(list(c["patches"].values()))
            c["tiers"] = {k: e for k, e in ((k, estimate(name, x)) for k, x in t[name].groupby("tier")) if enough(e)}
            if name in ("opening", "plant_behind", "saving"):
                c["within_map"] = estimate(name, t[name], within_map=True)
            if name == "opening":
                c["maps"] = {m: e for m, e in ((m, estimate(name, x)) for m, x in t[name].groupby("map")) if enough(e)}
                c["map_spread"] = spread(list(c["maps"].values()))
        c["year_spread"] = spread([v["all"] for v in c["years"].values() if enough(v["all"])])
    for y in years:
        p = {n: out["claims"][n]["years"][y]["held"]["p"] for n in EFFECTS if enough(out["claims"][n]["years"][y]["held"])}
        fixed = holm(p)
        for n in names:
            c = out["claims"][n]
            v = c["years"][y]
            v["p_holm"] = fixed.get(n)
            size = (c["pooled"] or {"effect": 0})["effect"]
            if n == "agents" and out["agent_cells"][y]:  # what the exploring part promised
                cells = out["agent_cells"][y]
                size = np.average([abs(k["explore"]) for k in cells], weights=[k["held_maps"] for k in cells])
                v["promised"] = size
            v["verdict"] = verdict(n, v["held"], size, fixed.get(n))
    for key in ("patch_spread", "year_spread"):
        fixed = holm({n: out["claims"][n][key]["p"] for n in names if out["claims"][n][key]})
        for n, p in fixed.items():
            out["claims"][n][key]["p_holm"] = p
    for n in names:
        out["claims"][n]["overall"] = overall({y: v["verdict"] for y, v in out["claims"][n]["years"].items()})
    out["comebacks"] = {"all": comebacks(g, r), **{y: comebacks(g[g.year == y], r) for y in years}}
    rng = np.random.default_rng(1)
    out["habits"] = {y: habits(g[g.year == y], r[r.year == y], rng) for y in years}
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("warehouse", type=pathlib.Path)
    ap.add_argument("raw", type=pathlib.Path)
    ap.add_argument("--years", type=int, nargs="+", default=[2022, 2023, 2024, 2025])
    ap.add_argument("--out", type=pathlib.Path, default=pathlib.Path(__file__).with_name("years.json"))
    a = ap.parse_args()
    g, r, counts = load(a.warehouse, a.raw, a.years)
    out = {**counts, **study(g, r)}
    a.out.write_text(json.dumps(out, indent=1, default=float) + "\n")


if __name__ == "__main__":
    main()
