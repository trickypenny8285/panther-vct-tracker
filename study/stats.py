"""The few statistical tools the study needs: team strength, regression with errors clustered by
series, shrinkage, and the Holm correction."""
from __future__ import annotations

import dataclasses
import hashlib

import numpy as np
import pandas as pd
from scipy import stats as st


@dataclasses.dataclass
class Fit:
    beta: np.ndarray
    se: np.ndarray
    n: int
    clusters: int

    def p(self, i: int = 0) -> float:
        return float(2 * st.t.sf(abs(self.beta[i] / self.se[i]), self.clusters - 1))

    def ci(self, i: int = 0) -> tuple[float, float]:
        half = st.t.ppf(0.975, self.clusters - 1) * self.se[i]
        return float(self.beta[i] - half), float(self.beta[i] + half)


def ols(y, x: list, cluster, absorb=None, intercept: bool = True) -> Fit:
    """Least squares with cluster-robust errors. `absorb` gives every group its own baseline."""
    y = np.asarray(y, float)
    X = np.column_stack([np.asarray(c, float) for c in x])
    codes = pd.factorize(np.asarray(cluster))[0]
    lost = 0
    if absorb is not None:
        g = pd.factorize(np.asarray(absorb))[0]
        size = np.bincount(g)
        y = y - (np.bincount(g, y) / size)[g]
        X = np.column_stack([c - (np.bincount(g, c) / size)[g] for c in X.T])
        lost = len(size)
    elif intercept:
        X = np.column_stack([X, np.ones(len(y))])
    bread = np.linalg.pinv(X.T @ X)
    beta = bread @ X.T @ y
    e = y - X @ beta
    G, (n, k) = codes.max() + 1, X.shape
    scores = np.column_stack([np.bincount(codes, c * e, G) for c in X.T])
    # Baselines that sit inside a cluster (one per map) cost no extra degrees of freedom.
    nested = absorb is not None and pd.Series(codes).groupby(g).nunique().max() == 1
    k += 0 if nested else lost
    V = bread @ (scores.T @ scores) @ bread * G / (G - 1) * (n - 1) / (n - k)
    return Fit(beta, np.sqrt(np.diag(V)), n, G)


def fold_of(series, folds: int = 10) -> np.ndarray:
    return np.array([int(hashlib.md5(f"fold:{s}".encode()).hexdigest(), 16) % folds for s in series])


def _ridge(rows: pd.DataFrame, teams: dict, penalty: float) -> np.ndarray:
    D = np.zeros((len(rows), len(teams)))
    i = np.arange(len(rows))
    D[i, rows["team"].map(teams)] = 1
    D[i, rows["opp"].map(teams)] = -1
    return np.linalg.solve(D.T @ D + penalty * np.eye(len(teams)), D.T @ rows["margin"].to_numpy())


def strength(team_maps: pd.DataFrame, penalty: float | None = None):
    """Expected round-share gap per map, from a model that never saw that map's series.

    Returns (one row per map with `team`, `opp`, `gap`; ratings per fold; penalty; error table).
    A gap of 0.10 means the team is expected to take 55% of rounds against 45%."""
    one = team_maps.sort_values(["game", "team"]).drop_duplicates("game").copy()
    one["margin"] = (one.score - one.opp_score) / (one.score + one.opp_score)
    one["fold"] = fold_of(one.series)
    teams = {t: i for i, t in enumerate(sorted(set(one.team) | set(one.opp)))}

    def fit(pen):
        gap, ratings = np.zeros(len(one)), {}
        for f in range(10):
            r = _ridge(one[one.fold != f], teams, pen)
            ratings[f] = r
            m = (one.fold == f).to_numpy()
            gap[m] = r[one.team[m].map(teams)] - r[one.opp[m].map(teams)]
        return gap, ratings

    errors = {}
    if penalty is None:  # chosen on the exploring part only
        explore = (~one.holdout).to_numpy()
        for pen in (0.5, 1, 2, 3, 5, 8, 13, 20):
            errors[pen] = float(np.mean((one.margin - fit(pen)[0])[explore] ** 2))
        penalty = min(errors, key=errors.get)
    one["gap"], ratings = fit(penalty)
    ratings = pd.DataFrame(ratings, index=list(teams))
    return one[["game", "series", "fold", "team", "opp", "gap", "margin"]], ratings, penalty, errors


def shrink(est, se) -> tuple[np.ndarray, float]:
    """Empirical Bayes toward zero (DerSimonian-Laird spread). Returns estimates and the spread."""
    est, se = np.asarray(est, float), np.asarray(se, float)
    w = 1 / se**2
    mean = np.sum(w * est) / w.sum()
    q = np.sum(w * (est - mean) ** 2)
    tau2 = max(0.0, (q - (len(est) - 1)) / (w.sum() - np.sum(w**2) / w.sum()))
    return est * tau2 / (tau2 + se**2), float(np.sqrt(tau2))


def holm(p: list[float]) -> list[float]:
    order, out, worst = np.argsort(p), np.zeros(len(p)), 0.0
    for rank, i in enumerate(order):
        worst = max(worst, min(1.0, (len(p) - rank) * p[i]))
        out[i] = worst
    return out.tolist()


def wilson(k: float, n: float) -> tuple[float, float]:
    z = 1.96
    c, h = (k + z * z / 2) / (n + z * z), z * np.sqrt(k * (n - k) / n + z * z / 4) / (n + z * z)
    return float(c - h), float(c + h)


def comeback_if_even(mine: int, theirs: int) -> float:
    """Chance of winning the map from this score if every round left were a coin flip."""
    ahead = np.zeros((14, 14))
    for a in range(13, -1, -1):
        for b in range(13, -1, -1):
            if a == 13 or b == 13:
                ahead[a, b] = 1.0 if b < 13 else 0.0
            elif a == b == 12:
                ahead[a, b] = 0.5
            else:
                ahead[a, b] = (ahead[a + 1, b] + ahead[a, b + 1]) / 2
    return float(ahead[mine, theirs])
