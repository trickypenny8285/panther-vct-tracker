"""One function per question. Each takes the tables (one part, or one tier of it) and returns plain
numbers. Unless noted, an effect is in points of round win chance after allowing for the map, the
side and the strength gap, with errors clustered by series."""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats as st

from .stats import comeback_if_even, fold_of, ols, shrink, wilson


def effect(f, i: int = 0, scale: float = 1.0) -> dict:
    lo, hi = f.ci(i)
    return {"est": f.beta[i] * scale, "lo": lo * scale, "hi": hi * scale, "p": f.p(i), "n": f.n, "series": f.clusters}


def rate(x: pd.Series, series: pd.Series | None = None) -> dict:
    """A plain percentage with its 95% range. Rounds of one series share the same two teams, so the
    range is widened for that when the series is given (matched on the row label)."""
    n, x = len(x), x.astype(float)
    if not n:
        return {"rate": np.nan, "lo": np.nan, "hi": np.nan, "n": 0}
    lo, hi = wilson(x.sum(), n)
    if series is not None:
        by = series.reindex(x.index)
        e = (x - x.mean()).groupby(by.to_numpy()).sum()
        se2, simple = (e**2).sum() / n**2 * len(e) / max(1, len(e) - 1), x.mean() * (1 - x.mean()) / n
        if simple and se2 > simple:  # shrink the sample to its effective size
            lo, hi = wilson(x.sum() * simple / se2, n * simple / se2)
    return {"rate": x.mean(), "lo": lo, "hi": hi, "n": n}


def common(d: pd.DataFrame, least: int = 20) -> pd.DataFrame:
    """Only maps played in at least 20 series: fewer can't say anything about the map."""
    return d[d.groupby("map").series.transform("nunique") >= least]


def by_map(R: pd.DataFrame) -> pd.DataFrame:
    """How attack-sided each map is, allowing for strength, from non-pistol rounds and pistols apart."""
    rows = []
    for m, d in common(R).groupby("map"):
        f = ols(d.a_won - 0.5, [np.ones(len(d)), d.gap], d.series, intercept=False)
        e = effect(f)
        pistols = d[d.pistol]
        rows.append({"map": m, "maps": d.game.nunique(), "attack": 0.5 + e["est"], "lo": 0.5 + e["lo"], "hi": 0.5 + e["hi"],
                     "pistol_attack": pistols.a_won.mean(), "plant": d.plant.mean(), "p": e["p"]})
    return pd.DataFrame(rows).sort_values("attack", ascending=False)


def after_pistol(R: pd.DataFrame) -> pd.DataFrame:
    """Edge of the pistol winner in each later round of the same half. A pistol win that carried no
    information would sit at zero; the last rounds of the half are the placebo."""
    rows = []
    for k in range(2, 13):
        d = R[(R.in_half == k) & R.pistol_s.notna()]
        f = ols(d.a_won, [d.pistol_s, d.gap], d.series, absorb=d["map"])
        rows.append({"round": k, **effect(f), "raw": (d.s == d.pistol_s).mean()})
    return pd.DataFrame(rows)


def early_rounds(R: pd.DataFrame, T: pd.DataFrame) -> dict:
    """Conversion of the pistol, what breaking the second round is worth, and pistols and maps."""
    H = R[R.half < 3].pivot_table(index=["game", "half"], columns="in_half", values="s")
    # A map can end in round 13, 14 or 15, so only halves that got that far count.
    two, three = H.dropna(subset=[2]), H.dropna(subset=[2, 3])
    both = three[1] == three[2]
    out = {"win_r2_after_pistol": rate(two[1] == two[2]), "win_r2_and_r3": rate(both & (three[1] == three[3])),
           "r3_after_winning_both": rate((three[3] == three[1])[both]),
           "r3_for_pistol_winner_after_losing_r2": rate((three[3] == three[1])[~both])}
    p = R[R.pistol].copy()
    wins = pd.concat([p[["game", "a_team", "a_won"]].set_axis(["game", "team", "w"], axis=1),
                      p[["game", "d_team", "d_won"]].set_axis(["game", "team", "w"], axis=1)]).groupby(["game", "team"]).w.sum()
    t = T.set_index(["game", "team"]).join(wins)
    for k in (0, 1, 2):
        out[f"map_win_with_{k}_pistols"] = rate(t[t.w == k].won)
    one = t.reset_index().sort_values(["game", "team"]).drop_duplicates("game")
    out["map_win_per_pistol"] = effect(ols(one.won, [one.w - 1, one.gap], one.series))
    return out


def pistol_worth(R: pd.DataFrame) -> dict:
    """Rounds 2 to 12 of the first half (always played in full): how many more does the pistol winner
    take than the pistol loser would have with the same teams and side? The pistol itself not counted."""
    d = R[(R.half == 1) & (R.in_half >= 2)]
    g = d.groupby("game").agg(won=("a_won", "sum"), pistol_s=("pistol_s", "first"), gap=("gap", "first"), series=("series", "first"), map=("map", "first"))
    out = {"extra_rounds": effect(ols(g.won, [g.pistol_s, g.gap], g.series, absorb=g["map"]), scale=2)}
    d = R[(R.in_half == 4) & R.pistol_s.notna()]
    won = d.s == d.pistol_s
    for label, m in (("won 2, lost 3", (d.s2 == d.pistol_s) & (d.s1 != d.pistol_s)), ("won 2 and 3", (d.s2 == d.pistol_s) & (d.s1 == d.pistol_s)),
                     ("lost 2 and 3", (d.s2 != d.pistol_s) & (d.s1 != d.pistol_s))):
        out[f"wins round 4 after: {label}"] = rate(won[m], R.series)
    return out


def second_half_side(T: pd.DataFrame) -> dict:
    """Trailing 3-9 to 5-7 at half-time: is it better to attack or to defend in the second half?"""
    d = T[T.half_score.between(3, 5)]
    return effect(ols(d.won, [(d.first_side == "def").astype(int), d.gap], d.series, absorb=d["map"] + d.half_score.astype(str)))


def any_round_and_map(R: pd.DataFrame, T: pd.DataFrame) -> pd.DataFrame:
    """For each round number, how much winning it goes with winning the map. Any single round is worth
    something, so the pistol has to be read against its neighbours."""
    won = T.set_index(["game", "team"]).won
    rows = []
    for k in range(1, 19):
        d = R[R["round"] == k]
        y = won.reindex(pd.MultiIndex.from_arrays([d.game, d.a_team])).to_numpy()
        f = ols(y, [d.s, d.gap], d.series, absorb=d["map"])
        rows.append({"round": k, **effect(f, scale=2)})
    return pd.DataFrame(rows)


def opening(R: pd.DataFrame) -> dict:
    out = {}
    d = R[R.fk != 0]
    out["attack_with"] = rate(d[d.fk == 1].a_won, R.series)
    out["attack_without"] = rate(d[d.fk == -1].a_won, R.series)
    out["defense_with"] = rate(d[d.fk == -1].d_won, R.series)
    out["defense_without"] = rate(d[d.fk == 1].d_won, R.series)
    out["attack_gets_it"] = rate(d.fk == 1, R.series)
    out["edge"] = effect(ols(d.a_won, [d.fk, d.gap], d.series, absorb=d["map"]), scale=2)
    out["edge_same_map"] = effect(ols(d.a_won, [d.fk], d.series, absorb=d.game + d.half.astype(str)), scale=2)
    # Does the kill help one side more? Compare each side's win rate with the kill to its own average.
    full = d[~d.pistol & ~d.in_half.isin([2, 3])]
    out["attack_with_gun_rounds"] = rate(full[full.fk == 1].a_won, R.series)
    out["defense_with_gun_rounds"] = rate(full[full.fk == -1].d_won, R.series)
    return out


def opening_by_map(R: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for m, d in common(R[R.fk != 0]).groupby("map"):
        e = effect(ols(d.a_won, [d.fk, d.gap], d.series), scale=2)
        rows.append({"map": m, "attack_with": d[d.fk == 1].a_won.mean(), "defense_with": d[d.fk == -1].d_won.mean(),
                     "attack_gets_it": (d.fk == 1).mean(), **e})
    return pd.DataFrame(rows).sort_values("est", ascending=False)


def plants(R: pd.DataFrame) -> dict:
    out = {"plant_rate": rate(R.plant, R.series), "win_with": rate(R[R.plant == 1].a_won, R.series), "win_without": rate(R[R.plant == 0].a_won, R.series)}
    for label, k in (("ahead", 1), ("behind", -1)):
        d = R[R.fk == k]
        out[f"plant_rate_{label}"] = rate(d.plant, R.series)
        out[f"win_with_{label}"] = rate(d[d.plant == 1].a_won, R.series)
        out[f"win_without_{label}"] = rate(d[d.plant == 0].a_won, R.series)
    d = R[R.fk == -1]
    out["edge_behind"] = effect(ols(d.a_won, [d.plant, d.gap], d.series, absorb=d["map"]))
    out["edge_behind_same_map"] = effect(ols(d.a_won, [d.plant], d.series, absorb=d.game + d.half.astype(str)))
    lost = R[R.plant == 1]
    out["how_plants_end"] = lost.how.value_counts(normalize=True).round(4).to_dict()
    out["how_no_plant_ends"] = pd.Series(np.where(R.a_won == 1, "attack kills all", R.how))[(R.plant == 0).to_numpy()].value_counts(normalize=True).round(4).to_dict()
    return out


def plants_by_map(R: pd.DataFrame) -> pd.DataFrame:
    return common(R).groupby("map").apply(lambda d: pd.Series({
        "plant_rate": d.plant.mean(), "post_plant_win": d[d.plant == 1].a_won.mean(),
        "win_without_plant": d[d.plant == 0].a_won.mean(), "n": len(d)}), include_groups=False).reset_index()


def saving_frame(R: pd.DataFrame) -> pd.DataFrame:
    d = R[R.s1.notna() & R.prev_a_alive.notna() & R.prev_d_alive.notna()].copy()
    a_lost = d.s1 == -1
    d["saved"] = np.where(a_lost, d.prev_a_alive, d.prev_d_alive)        # survivors of last round's loser
    d["winner_alive"] = np.where(a_lost, d.prev_d_alive, d.prev_a_alive)
    d["y"] = np.where(a_lost, d.a_won, d.d_won)                          # did that loser win this round?
    d["lgap"] = np.where(a_lost, d.gap, -d.gap)
    d["other_half"] = np.where(a_lost, d.a_other_half, d.d_other_half)
    d["lost_plant"] = np.where(a_lost, d.prev_plant, np.nan)
    d["guns"] = np.where(a_lost, d.prev_a_rifle + d.prev_a_op, d.prev_d_rifle + d.prev_d_op) > 0
    d["two_losses"] = (d.s2 == d.s1).astype(int)
    d["three_losses"] = ((d.s2 == d.s1) & (d.s3 == d.s1)).astype(int)
    d["cell"] = d["map"] + np.where(a_lost, "A", "D") + d.in_half.astype(str)
    return d


def saving(R: pd.DataFrame) -> dict:
    d = saving_frame(R)
    d = d[d.in_half >= 4]  # after the pistol, second and bonus rounds
    out = {"next_round_by_survivors": {int(k): {**rate(x.y, R.series), "winner_alive": x.winner_alive.mean()} for k, x in d.groupby("saved")}}
    x = lambda q: [q.saved, q.winner_alive, q.lgap, q.two_losses, q.three_losses]
    out["per_survivor"] = effect(ols(d.y, x(d), d.series, absorb=d.cell))
    g = d[d.guns]
    out["per_survivor_loser_had_rifles"] = effect(ols(g.y, x(g), g.series, absorb=g.cell))
    out["per_winner_survivor"] = effect(ols(d.y, x(d), d.series, absorb=d.cell), 1)
    out["two_plus_vs_none"] = effect(ols(*(lambda q: (q.y, [(q.saved >= 2).astype(int), q.winner_alive, q.lgap, q.two_losses, q.three_losses], q.series))(d[d.saved != 1]), absorb=d[d.saved != 1].cell))
    # A stricter strength control: how that team did in the other half of this same map.
    o = d.dropna(subset=["other_half"])
    out["per_survivor_other_half_control"] = effect(ols(o.y, [*x(o), o.other_half], o.series, absorb=o.cell))
    return out


def plant_in_a_loss(R: pd.DataFrame) -> dict:
    """Attackers earn money for a plant even when they lose the round. Does it show in the next one?"""
    d = saving_frame(R)
    d = d[d.lost_plant.notna() & (d.in_half >= 4)]
    x = [d.lost_plant, d.saved, d.winner_alive, d.lgap, d.two_losses, d.three_losses, d.guns]
    return {"next_after_plant": rate(d[d.lost_plant == 1].y, R.series), "next_after_no_plant": rate(d[d.lost_plant == 0].y, R.series),
            "edge": effect(ols(d.y, x, d.series, absorb=d.cell)),
            "edge_without_survivor_controls": effect(ols(d.y, [x[0], *x[3:6]], d.series, absorb=d.cell))}


def bonus_round(R: pd.DataFrame) -> dict:
    """Round 3 of a half after one team won the pistol and round 2. `kills` is how many of the
    winners died in round 2: the guns they lose are the ones they meant to keep for round 3."""
    d = R[(R.in_half == 3) & (R.s1 == R.s2)].copy()
    lead_attacks = d.s1 == 1
    d["kills"] = 5 - np.where(lead_attacks, d.prev_a_alive, d.prev_d_alive)
    d["y"] = np.where(lead_attacks, d.d_won, d.a_won)      # did the team that is 0-2 down win?
    d["lgap"] = np.where(lead_attacks, -d.gap, d.gap)
    d["cell"] = d["map"] + lead_attacks.astype(str)
    return {"by_kills": {int(k): rate(x.y, R.series) for k, x in d.groupby("kills")},
            "per_kill": effect(ols(d.y, [d.kills, d.lgap], d.series, absorb=d.cell)),
            "leader_wins": rate(1 - d.y, R.series), "leader_wins_attacking": rate(1 - d[lead_attacks].y, R.series), "leader_wins_defending": rate(1 - d[~lead_attacks].y, R.series)}


def round_after(R: pd.DataFrame) -> dict:
    """The short pattern behind 'momentum': the next round by how many in a row were just lost."""
    d = R[(R.in_half >= 5) & R.s3.notna()]
    out = {}
    for label, m in (("one", d.s1 != d.s2), ("two", (d.s1 == d.s2) & (d.s2 != d.s3)), ("three or more", (d.s1 == d.s2) & (d.s2 == d.s3))):
        q = d[m]
        out[label] = {"raw": rate(q.s == q.s1, R.series), **effect(ols(q.a_won, [q.s1, q.gap], q.series, absorb=q["map"]))}
    return out


def momentum(R: pd.DataFrame, seed: int = 0, shuffles: int = 400) -> dict:
    """Is a win after wins more common than the same results in random order? Each side of a half is
    shuffled within itself, so strength, map, side and the final score of the half stay the same."""
    d = R[(R.half < 3) & (R.in_half >= 4)]
    size = d.groupby(["game", "half"]).s.transform("size")
    M = d[size == 9].pivot(index=["game", "half"], columns="in_half", values="s").to_numpy()
    rng = np.random.default_rng(seed)

    def after(m, run):
        w = np.ones((len(m), 9 - run), bool); l = w.copy()
        for j in range(run):
            w &= m[:, j:9 - run + j] == 1
            l &= m[:, j:9 - run + j] == -1
        nxt = m[:, run:]
        return ((nxt == 1) & w | (nxt == -1) & l).sum() / (w | l).sum()

    out = {}
    for run in (1, 2, 3):
        real = after(M, run)
        null = np.array([after(rng.permuted(M, axis=1), run) for _ in range(shuffles)])
        out[run] = {"real": real, "random_order": null.mean(), "est": real - null.mean(),
                    "lo": real - np.quantile(null, .975), "hi": real - np.quantile(null, .025),
                    "p": float(2 * st.norm.sf(abs(real - null.mean()) / null.std())), "halves": len(M)}
    return out


ROLES = {
    "Duelist": "Jett Raze Phoenix Reyna Yoru Neon Iso Waylay".split(),
    "Initiator": "Sova Breach Skye Kay/O Fade Gekko Tejo".split(),
    "Controller": "Brimstone Omen Viper Astra Harbor Clove".split(),
    "Sentinel": "Sage Cypher Killjoy Chamber Deadlock Vyse Veto".split(),
}
ROLE_OF = {a: r for r, names in ROLES.items() for a in names}


def one_per_map(T: pd.DataFrame) -> pd.DataFrame:
    return T.sort_values(["game", "team"]).drop_duplicates("game")


def role_counts(comps: pd.Series) -> pd.DataFrame:
    return pd.DataFrame([{r: sum(ROLE_OF.get(a) == r for a in c.split(",")) for r in ROLES} for c in comps], index=comps.index)


def makeup(T: pd.DataFrame) -> dict:
    one = one_per_map(T)
    A, B = role_counts(one.comp), role_counts(one.opp_comp)
    tests = {"two or more duelists": lambda r: r.Duelist >= 2,
             "two or more controllers": lambda r: r.Controller >= 2, "no sentinel": lambda r: r.Sentinel == 0,
             "two or more sentinels": lambda r: r.Sentinel >= 2, "two or more initiators": lambda r: r.Initiator >= 2}
    out = {}
    for name, t in tests.items():
        diff = t(A).astype(int) - t(B).astype(int)
        f = ols(one.share - 0.5, [diff, one.gap], one.series, intercept=False)
        differ = one[diff != 0]
        out[name] = {**effect(f), "rounds": int((differ.score + differ.opp_score).sum()), "used": float((t(A).mean() + t(B).mean()) / 2), "maps_that_differ": int((diff != 0).sum())}
    return out


def agent_map(T: pd.DataFrame, least: int = 30) -> pd.DataFrame:
    """Round-share edge of having an agent the other team doesn't, per map."""
    rows = []
    for m, d in one_per_map(T).groupby("map"):
        mine, theirs = d.comp.str.split(",").map(set), d.opp_comp.str.split(",").map(set)
        for agent in sorted(set().union(*mine, *theirs)):
            diff = mine.map(lambda c: agent in c).astype(int) - theirs.map(lambda c: agent in c).astype(int)
            if (diff != 0).sum() < least:
                continue
            f = ols(d.share - 0.5, [diff, d.gap], d.series, intercept=False)
            picks = (mine.map(lambda c: agent in c).mean() + theirs.map(lambda c: agent in c).mean()) / 2
            differ = d[diff != 0]
            rows.append({"map": m, "agent": agent, **effect(f), "rounds": int((differ.score + differ.opp_score).sum()), "se": f.se[0], "maps_that_differ": int((diff != 0).sum()), "pick_rate": picks})
    t = pd.DataFrame(rows)
    if len(t) > 2:
        t["shrunk"], spread = shrink(t.est, t.se)
        t.attrs["spread"] = spread
    return t


def comebacks(T: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for (h, side), d in T[T.half_score < 6].groupby(["half_score", "first_side"]):
        rows.append({"half": f"{h}-{12 - h}", "second_side": "def" if side == "atk" else "atk", **rate(d.won), "even": comeback_if_even(h, 12 - h),
                     "avg_gap": d.gap.mean()})
    for h, d in T[T.half_score <= 6].groupby("half_score"):
        rows.append({"half": f"{h}-{12 - h}", "second_side": "all", **rate(d.won), "even": comeback_if_even(h, 12 - h), "avg_gap": d.gap.mean()})
    return pd.DataFrame(rows)


def orbs(R: pd.DataFrame) -> dict:
    d = R[R.half < 3].copy()
    d["diff"] = np.sign(d.a_orbs - d.d_orbs)
    h = d.groupby(["game", "half"]).s
    out = {"attack_per_round": d.a_orbs.mean(), "defense_per_round": d.d_orbs.mean(),
           "same_round": effect(ols(d.a_won, [d["diff"], d.gap], d.series, absorb=d["map"]), scale=2)}
    for k in (1, 2, 3, 4):
        q = d.assign(nxt=h.shift(-k)).dropna(subset=["nxt"])
        q = q[q.in_half >= 3]
        x = [q["diff"], q.gap, q.s, q.a_alive, q.d_alive]
        out[f"round_plus_{k}"] = effect(ols((q.nxt + 1) / 2, x, q.series, absorb=q["map"] + q.in_half.astype(str)), scale=2)
    return out


HABITS = {  # name: (rounds it is measured on, did it happen, side it belongs to)
    "opening kill on attack": lambda R: (R.fk != 0, R.fk == 1, "a"),
    "opening kill on defense": lambda R: (R.fk != 0, R.fk == -1, "d"),
    "closing 5v4s on attack": lambda R: (R.fk == 1, R.a_won == 1, "a"),
    "closing 5v4s on defense": lambda R: (R.fk == -1, R.d_won == 1, "d"),
    "winning 4v5s on attack": lambda R: (R.fk == -1, R.a_won == 1, "a"),
    "winning 4v5s on defense": lambda R: (R.fk == 1, R.d_won == 1, "d"),
    "getting the plant": lambda R: (R.fk != 9, R.plant == 1, "a"),
    "stopping the plant": lambda R: (R.fk != 9, R.plant == 0, "d"),
    "winning after planting": lambda R: (R.plant == 1, R.a_won == 1, "a"),
    "retaking": lambda R: (R.plant == 1, R.d_won == 1, "d"),
    "pistols": None,
}


def habit_rows(R: pd.DataFrame, name: str) -> pd.DataFrame:
    """One row per chance: whose it was, whether it came off, and both teams' ratings."""
    def side_rows(d, side, y):
        o = "d" if side == "a" else "a"
        return pd.DataFrame({"team": d[f"{side}_team"], "series": d.series, "cell": d["map"] + side, "y": y.astype(float),
                             "rating": d[f"{side}_rating"], "opp": d[f"{o}_rating"], "split": d["split"]})
    if name == "pistols":
        p = R[R.pistol]
        return pd.concat([side_rows(p, "a", p.a_won), side_rows(p, "d", p.d_won)])
    mask, hit, side = HABITS[name](R)
    return side_rows(R[mask], side, hit[mask])


def habits(R: pd.DataFrame, least: int = 20) -> pd.DataFrame:
    """Which habits go with strength, and which are a stable trait of a team?

    `strong_minus_weak`: points between a team at the 75th and one at the 25th percentile of
    strength, against the same opponent. Ratings come from other series only (see frame.py).
    `reliability`: agreement between two separate halves of a team's series, 0 to 1."""
    rated = pd.concat([R.a_rating, R.d_rating]).dropna()
    width = rated.quantile(.75) - rated.quantile(.25)
    rows = []
    for name in HABITS:
        d = habit_rows(R, name)
        q = d.dropna(subset=["rating", "opp"])
        f = ols(q.y, [q.rating, q.opp], q.series, absorb=q.cell)
        d["left"] = d.y - d.groupby("cell").y.transform("mean")
        half = d.groupby(["team", d.series.map(lambda x: fold_of([x], 2)[0])]).left.agg(["mean", "size"]).unstack()
        ok = half["size"].min(axis=1) >= least * (0.35 if name == "pistols" else 1)
        r = half["mean"][ok].corr().iloc[0, 1]
        rows.append({"habit": name, "average": d.y.mean(), "strong_minus_weak": f.beta[0] * width, "lo": f.ci(0)[0] * width,
                     "hi": f.ci(0)[1] * width, "p": f.p(0), "n": len(q), "series": f.clusters, "reliability": 2 * r / (1 + r), "teams": int(ok.sum())})
    return pd.DataFrame(rows)


def _parts(R: pd.DataFrame) -> dict:
    out = {}
    for side, name, k in (("a", "attack", 1), ("d", "defense", -1)):
        v = []
        for top in (True, False):
            d = R[(R[f"{side}_tier"] == ("top" if top else "bottom")) & (R.fk != 0)]
            won, first = d[f"{side}_won"].to_numpy(), (d.fk == k).to_numpy()
            v.append((first.mean(), won[first].mean(), won[~first].mean(), len(d)))
        (o1, c1, s1, n1), (o0, c0, s0, n0) = v
        o, c, s = (o1 + o0) / 2, (c1 + c0) / 2, (s1 + s0) / 2
        out[name] = {"top": v[0], "bottom": v[1], "gap": o1 * c1 + (1 - o1) * s1 - o0 * c0 - (1 - o0) * s0,
                     "opening": (o1 - o0) * (c - s), "closing": (c1 - c0) * o, "stealing": (s1 - s0) * (1 - o)}
    return out


def gap_between_good_and_bad(R: pd.DataFrame, draws: int = 300, seed: int = 0) -> dict:
    """Split the round-win gap between the strongest and weakest quarter of teams into taking more
    opening duels, closing 5v4s, and winning 4v5s. The parts add up to the whole gap. Ranges come
    from redrawing whole series."""
    use = R[(R.a_tier.isin(["top", "bottom"]) | R.d_tier.isin(["top", "bottom"])) & (R.fk != 0)]
    out = _parts(use)
    rng = np.random.default_rng(seed)
    rows = {k: v for k, v in use.reset_index(drop=True).groupby("series").indices.items()}
    keys, boot = list(rows), []
    small = use[["a_tier", "d_tier", "fk", "a_won", "d_won"]].reset_index(drop=True)
    for _ in range(draws):
        pick = np.concatenate([rows[keys[i]] for i in rng.integers(0, len(keys), len(keys))])
        boot.append(_parts(small.take(pick)))
    for name, v in out.items():
        for part in ("gap", "opening", "closing", "stealing"):
            b = [x[name][part] for x in boot]
            v[part] = {"est": v[part], "lo": np.quantile(b, .025), "hi": np.quantile(b, .975)}
    total = lambda x: sum(x[n]["closing"] + x[n]["stealing"] - x[n]["opening"] for n in ("attack", "defense")) / 2
    plain = {n: {p: out[n][p]["est"] for p in ("closing", "stealing", "opening")} for n in out}
    b = np.array([total(x) for x in boot])
    out["after_minus_opening"] = {"est": total(plain), "lo": np.quantile(b, .025), "hi": np.quantile(b, .975),
                                  "p": float(2 * st.norm.sf(abs(total(plain)) / b.std())), "n": len(use)}
    return out


def entry_roles(R: pd.DataFrame, P: pd.DataFrame) -> pd.DataFrame:
    """Who takes the opening kill, next to how often each role is on the team."""
    rows = []
    share = P.assign(role=P.agent.map(ROLE_OF)).groupby("role").rounds.sum()
    share = share / share.sum()
    for side, k in (("a", 1), ("d", -1)):
        d = R[R.fk == k]
        role = d[f"{side}_fk_agent"].map(ROLE_OF)
        for r in ROLES:
            q = d[role == r]
            rows.append({"side": side, "role": r, "share_of_opening_kills": (role == r).mean(), "share_of_players": share[r],
                         "win_after": q[f"{side}_won"].mean(), "n": len(q)})
    return pd.DataFrame(rows)


def op_kills(R: pd.DataFrame) -> dict:
    """Rounds where a team had an Operator kill. Getting the kill is part of winning, so this only
    describes; the fairer view is whether the edge differs by side."""
    d = R[~R.pistol]
    return {"attack_uses": (d.a_op > 0).mean(), "defense_uses": (d.d_op > 0).mean(),
            "attack_win": rate(d[(d.a_op > 0) & (d.d_op == 0)].a_won, R.series), "defense_win": rate(d[(d.d_op > 0) & (d.a_op == 0)].d_won, R.series)}


def overtime(R: pd.DataFrame, T: pd.DataFrame) -> dict:
    d = R[R["round"] == 25]
    t = T.set_index(["game", "team"]).won
    y = t.reindex(pd.MultiIndex.from_arrays([d.game, d.a_team])).to_numpy()
    return {"maps": d.game.nunique(), "share_of_maps": d.game.nunique() / R.game.nunique(), "first_attackers_win_map": rate(pd.Series(y))}


def start_side(T: pd.DataFrame) -> pd.DataFrame:
    """Does it matter for the map which side a team starts on?"""
    a = T[T.first_side == "atk"]
    rows = [{"map": m, **effect(ols(d.won - .5, [np.ones(len(d)), d.gap], d.series, intercept=False))} for m, d in common(a).groupby("map")]
    rows.append({"map": "All", **effect(ols(a.won - .5, [np.ones(len(a)), a.gap], a.series, intercept=False))})
    return pd.DataFrame(rows)


def basics(R: pd.DataFrame, T: pd.DataFrame) -> dict:
    """The main numbers side by side, to see whether they differ between tiers."""
    e, o, p = early_rounds(R, T), opening(R), plants(R)
    return {"maps": R.game.nunique(), "attack_wins": rate(R.a_won, R.series), "win_r2_after_pistol": e["win_r2_after_pistol"],
            "r3_after_winning_both": e["r3_after_winning_both"], "attack_5v4": o["attack_with"], "defense_5v4": o["defense_with"],
            "plant_rate": p["plant_rate"], "win_with_plant": p["win_with"], "win_with_plant_behind": p["win_with_behind"]}
