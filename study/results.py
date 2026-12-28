"""Every number the report uses, from all maps together, in results.json. Totals only: no team or
player names.   python -m study.results TABLES_DIR   (run `study.claims --final` first)"""
import json
import pathlib
import sys

import pandas as pd

from . import questions as q
from .frame import load

OUT = pathlib.Path(__file__).parent / "results.json"


def clean(x):
    if isinstance(x, dict):
        return {str(k): clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [clean(v) for v in x]
    if isinstance(x, pd.DataFrame):
        return [clean(r) for r in x.to_dict("records")]
    if isinstance(x, str) or x is None:
        return x
    x = float(x)
    return None if x != x else int(x) if x == int(x) and abs(x) > 1 else float(f"{x:.6g}")


def main() -> None:
    folder = pathlib.Path(sys.argv[1])
    R, T, P = load(folder)
    one = q.one_per_map(T)
    tiers = {t: q.basics(R[R.tier == t], T[T.tier == t]) for t in ("Tier 1", "Tier 2")}
    out = {"data": json.loads((folder / "summary.json").read_text()), "tier_maps": one.tier.value_counts().to_dict(),
           "favorite_wins": ((one.gap > 0) == (one.won == 1)).mean(), "basics": q.basics(R, T), "tiers": tiers,
           "after_pistol": q.after_pistol(R), "early": q.early_rounds(R, T), "pistol_worth": q.pistol_worth(R),
           "round_and_map": q.any_round_and_map(R, T), "opening": q.opening(R), "opening_by_map": q.opening_by_map(R),
           "plants": q.plants(R), "maps": q.by_map(R), "saving": q.saving(R), "plant_loss": q.plant_in_a_loss(R), "bonus": q.bonus_round(R),
           "round_after": q.round_after(R), "momentum": q.momentum(R), "makeup": q.makeup(T), "comebacks": q.comebacks(T),
           "second_half_side": q.second_half_side(T), "orbs": q.orbs(R), "habits": q.habits(R), "gap": q.gap_between_good_and_bad(R),
           "entry": q.entry_roles(R, P), "overtime": q.overtime(R, T), "start_side": q.start_side(T),
           "claims": pd.read_csv(folder / "claims.csv")}
    OUT.write_text(json.dumps(clean(out), indent=1) + "\n")
    print("wrote", OUT, OUT.stat().st_size)


if __name__ == "__main__":
    main()
