"""Prove the code on made-up seasons: real teams, maps and schedule, but rounds drawn by known rules.

    python -m study.made_up WAREHOUSE RAW_DIR

"null": only team strength and side matter, so no claim about an effect may hold. "known": a pistol edge of 30
points in rounds 2 and 3, an opening kill worth 40, and 3 points per saved player.
"""
from __future__ import annotations

import pathlib
import sys

import numpy as np
import pandas as pd

from .load import load
from .years import EFFECTS, NO_EFFECTS, study


def season(g: pd.DataFrame, rng: np.random.Generator, known: bool) -> tuple[pd.DataFrame, pd.DataFrame]:
    teams = pd.unique(g[["team_a_id", "team_b_id"]].to_numpy().ravel())
    skill = dict(zip(teams, rng.normal(0, 0.06, len(teams))))
    rows, scores = [], []
    for m in g.itertuples():
        edge, score, att = skill[m.team_a_id] - skill[m.team_b_id], [0, 0], int(rng.random() < 0.5)
        n, pistol, saved, last = 0, None, 0, None
        while not (max(score) >= 13 and abs(score[0] - score[1]) >= 2):
            n += 1
            half = 1 if n <= 12 else 2 if n <= 24 else 3
            hr = n - (half - 1) * 12
            side = att if half == 1 else 1 - att if half == 2 else (att + n) % 2
            first = int(rng.random() < 0.5)
            p = 0.5 + edge + (0.01 if side else -0.01)
            if known:
                p += 0.2 if first else -0.2
                if half < 3 and hr in (2, 3):
                    p += 0.3 if pistol else -0.3
                if half < 3 and hr > 1:
                    p += (0.03 if last == 0 else -0.03) * (saved - 1.5)
            won = int(rng.random() < p)
            score[1 - won] += 1
            if hr == 1:
                pistol = won
            saved, last = int(rng.integers(0, 4)), won
            alive = (int(rng.integers(1, 6)), saved) if won else (saved, int(rng.integers(1, 6)))
            rows.append((m.game_id, n, won, side, half, hr, first, int(rng.random() < 0.65), *alive, *rng.binomial(1, 0.3, 2)))
        scores.append(score)
    cols = ["game_id", "round_no", "a_won", "a_att", "half", "half_round", "a_first", "planted", "alive_a", "alive_b", "orbs_a", "orbs_b"]
    r = pd.DataFrame(rows, columns=cols)
    g = g.assign(score_a=[s[0] for s in scores], score_b=[s[1] for s in scores])
    g["share"] = g.score_a / (g.score_a + g.score_b)
    keep = ["game_id", "series_id", "map", "patch", "year", "tier", "held", "team_a_id", "team_b_id"]
    return g, r.astype({"a_first": float}).merge(g[keep], on="game_id")


def main() -> None:
    g, _, _ = load(pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]), [2025])
    wrong = {n: 0 for n in EFFECTS + NO_EFFECTS}
    seasons = 20
    for seed in range(seasons):
        res = study(*season(g, np.random.default_rng(seed), known=False))["claims"]
        for n in EFFECTS:
            wrong[n] += res[n]["years"][2025]["held"]["p"] < 0.05
        for n in NO_EFFECTS:
            wrong[n] += res[n]["years"][2025]["verdict"] == "fails"
    print(f"null: of {seasons} seasons, uncorrected p < 0.05 (effects) or 'fails' (no effect):", wrong)
    res = [study(*season(g, np.random.default_rng(100 + s), known=True))["claims"] for s in range(5)]
    for n, truth in (("pistol_next", 30), ("opening", 40), ("saving", 3), ("plant_behind", 0), ("orbs", 0)):
        found = [x[n]["years"][2025]["all"] for x in res]
        print(f"known: {n} truth {truth}, found", [f"{e['effect']:.1f} ({e['low']:.1f} to {e['high']:.1f})" for e in found])


if __name__ == "__main__":
    main()
