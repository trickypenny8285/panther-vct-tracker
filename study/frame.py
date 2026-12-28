"""Load the tables and add what every question needs: strength gap, score, previous round."""
from __future__ import annotations

import json
import pathlib

import numpy as np
import pandas as pd

from .stats import _ridge, fold_of, strength


def load(folder: pathlib.Path):
    dtypes = {"series": str, "game": str, "patch": str, "team": str, "opp": str, "a_team": str, "d_team": str, "player": str}
    R = pd.read_csv(folder / "rounds.csv.gz", dtype=dtypes)
    T = pd.read_csv(folder / "team_maps.csv.gz", dtype=dtypes)
    P = pd.read_csv(folder / "players.csv.gz", dtype=dtypes)
    gaps, ratings, penalty, errors = strength(T)
    (folder / "strength.json").write_text(json.dumps({"penalty": penalty, "errors": errors}, indent=1))

    g = gaps.set_index("game")
    R = R.sort_values(["game", "round"]).reset_index(drop=True)
    # Expected edge in the chance of winning a round: half of the round-share gap.
    sign = np.where(R.a_team == R.game.map(g.team), 1, -1)
    R["gap"] = sign * R.game.map(g.gap) / 2
    T["gap"] = np.where(T.team == T.game.map(g.team), 1, -1) * T.game.map(g.gap) / 2
    T["share"] = T.score / (T.score + T.opp_score)
    split_ratings(R, T, penalty)

    R["half"] = np.select([R["round"] <= 12, R["round"] <= 24], [1, 2], 3)
    R["in_half"] = np.where(R["round"] <= 12, R["round"], np.where(R["round"] <= 24, R["round"] - 12, 0))
    R["fk"] = R.a_fk - R.d_fk  # +1 attackers got the opening kill, -1 defenders did
    R["pistol"] = R["round"].isin([1, 13])

    # Same half, earlier rounds: did today's attackers win them? (+1 / -1). Sides are fixed in a half.
    R["s"] = 2 * R.a_won - 1
    h = R.groupby(["game", "half"])
    for k in (1, 2, 3):
        R[f"s{k}"] = h.s.shift(k).where(R.half < 3)
    R["pistol_s"] = R.groupby(["game", "half"]).s.transform("first").where(R.half < 3)
    for c in ("a_alive", "d_alive", "a_rifle", "d_rifle", "a_op", "d_op", "how", "plant"):
        R[f"prev_{c}"] = h[c].shift(1).where(R.half < 3)
    # Score before the round, from the attackers' point of view.
    first = R.groupby("game").a_team.transform("first")
    w1 = (np.where(R.a_team == first, R.a_won, R.d_won))
    won_first = pd.Series(w1).groupby(R.game).cumsum() - w1
    before = R["round"] - 1
    mine = np.where(R.a_team == first, won_first, before - won_first)
    R["a_score"], R["d_score"] = mine, before - mine

    # Each team's share of rounds in the other half of the same map (regulation halves only).
    half = R[R.half < 3]
    share = pd.concat([half[["game", "half", f"{x}_team", f"{x}_won"]].set_axis(["game", "half", "team", "w"], axis=1)
                       for x in "ad"]).groupby(["game", "half", "team"]).w.mean()
    for x in "ad":
        key = pd.MultiIndex.from_arrays([R.game, 3 - R.half, R[f"{x}_team"]])
        R[f"{x}_other_half"] = np.where(R.half < 3, share.reindex(key).to_numpy(), np.nan)
    return R, T, P


def split_ratings(R: pd.DataFrame, T: pd.DataFrame, penalty: float, least_maps: int = 8) -> None:
    """Give every round both teams' ratings from *other* series, for questions about team habits.

    Exploring series are cut in two halves and each half is rated by the other. Held-back series are
    rated by the whole exploring part. Teams with too few maps there get no rating."""
    one = T.sort_values(["game", "team"]).drop_duplicates("game").copy()
    one["margin"] = (one.score - one.opp_score) / (one.score + one.opp_score)
    split = lambda d: np.where(d.holdout, 2, fold_of(d.series.unique(), 2)[pd.factorize(d.series)[0]])
    one["split"], R["split"] = split(one), split(R)
    for x in "ad":
        R[f"{x}_rating"], R[f"{x}_tier"] = np.nan, ""
    for part, source in ((0, one.split == 1), (1, one.split == 0), (2, one.split < 2)):
        s = one[source]
        teams = {t: i for i, t in enumerate(sorted(set(s.team) | set(s.opp)))}
        maps = pd.concat([s.team, s.opp]).value_counts()
        rating = pd.Series(_ridge(s, teams, penalty) / 2, index=list(teams))
        rating = rating[maps.reindex(rating.index) >= least_maps]
        tier = pd.Series("middle", index=rating.index)
        tier[rating >= rating.quantile(.75)] = "top"
        tier[rating <= rating.quantile(.25)] = "bottom"
        m = R["split"] == part
        for x in "ad":
            R.loc[m, f"{x}_rating"] = R.loc[m, f"{x}_team"].map(rating)
            R.loc[m, f"{x}_tier"] = R.loc[m, f"{x}_team"].map(tier).fillna("")
