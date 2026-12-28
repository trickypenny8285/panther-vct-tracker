"""Sanity checks on the tables, before any analysis. Fails loudly.   python -m study.checks TABLES_DIR"""
import pathlib
import sys

import pandas as pd

from .frame import load


def main() -> None:
    R, T, P = load(pathlib.Path(sys.argv[1]))
    n = len(R)
    print("rounds", n, "maps", R.game.nunique(), "team-maps", len(T))
    must = {
        "every round has one winner": ((R.a_won + R.d_won) == 1).all(),
        "round wins add up to the score": (T.set_index(["game", "team"]).score.groupby("game").sum()
                                            == R.groupby("game").size()).all(),
        "no team appears with six agents": (T.comp.str.count(",") == 4).all(),
        "defuse only with a plant": ((R.defuse == 1) & (R.plant == 0)).sum() == 0,
        "a series is on one side of the split": R.groupby("series").holdout.nunique().max() == 1,
    }
    soft = {
        "attackers won by explosion without a plant": ((R.how == "bombExploded") & (R.plant == 0)).mean(),
        "defuse recorded but not how it ended": ((R.how == "bombDefused") != (R.defuse == 1)).mean(),
        "explosion or time won by the wrong side": (((R.how == "bombExploded") & (R.a_won == 0)) |
                                                    (R.how.isin(["bombDefused", "timeExpired"]) & (R.a_won == 1))).mean(),
        "time ran out after a plant": ((R.how == "timeExpired") & (R.plant == 1)).mean(),
        "elimination with a loser alive": (((R.how == "opponentEliminated") & (R.a_won == 1) & (R.d_alive > 0)) |
                                           ((R.how == "opponentEliminated") & (R.a_won == 0) & (R.a_alive > 0))).mean(),
        "no opening kill": (R.fk == 0).mean(),
        "no how": R.how.isna().mean(),
        "survivors unknown": (R.a_alive.isna() | R.d_alive.isna()).mean(),
        "no kills by either team": ((R.a_kills + R.d_kills) == 0).mean(),
    }
    for k, v in must.items():
        print("OK  " if v else "FAIL", k)
    for k, v in soft.items():
        print(f"{v:8.3%} {k}")
    print(R.how.value_counts(normalize=True).round(4).to_dict())
    print(pd.Series(T.drop_duplicates("game").tier).value_counts().to_dict())
    if not all(must.values()):
        raise SystemExit("a check failed")


if __name__ == "__main__":
    main()
