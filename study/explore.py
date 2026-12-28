"""Print every question on the exploring part only.   python -m study.explore TABLES_DIR"""
import pathlib
import sys

import pandas as pd

from . import questions as q
from .frame import load


def main():
    R, T, P = load(pathlib.Path(sys.argv[1]))
    R, T, P = (x[~x.holdout].copy() for x in (R, T, P))
    pd.set_option("display.width", 220, "display.max_columns", 40, "display.max_rows", 400, "display.precision", 3)
    
    def short(x):
        if isinstance(x, dict):
            return {str(k): short(v) for k, v in x.items()}
        return x if isinstance(x, str) else [short(v) for v in x] if isinstance(x, (list, tuple)) else round(float(x), 4)

    def show(name, x):
        print(f"\n## {name}")
        if isinstance(x, pd.DataFrame):
            print(x)
        else:
            for k, v in short(x).items():
                print(f"  {k}: {v}")

    show("maps", q.by_map(R)); show("after pistol", q.after_pistol(R)); show("early", q.early_rounds(R, T))
    show("pistol worth", q.pistol_worth(R)); show("second half side", q.second_half_side(T)); show("round and map", q.any_round_and_map(R, T)); show("opening", q.opening(R)); show("opening by map", q.opening_by_map(R))
    show("plants", q.plants(R)); show("plants by map", q.plants_by_map(R)); show("saving", q.saving(R))
    show("plant in a loss", q.plant_in_a_loss(R)); show("bonus", q.bonus_round(R)); show("round after", q.round_after(R)); show("momentum", q.momentum(R)); show("makeup", q.makeup(T))
    a = q.agent_map(T); show(f"agents, true spread {a.attrs.get('spread')}", a.sort_values("shrunk"))
    show("comebacks", q.comebacks(T)); show("orbs", q.orbs(R)); show("habits", q.habits(R)); show("gap", q.gap_between_good_and_bad(R))
    show("entry", q.entry_roles(R, P)); show("op", q.op_kills(R)); show("overtime", q.overtime(R, T)); show("start side", q.start_side(T))
    show("tiers", {t: q.basics(R[R.tier == t], T[T.tier == t]) for t in ("Tier 1", "Tier 2")})


if __name__ == "__main__":
    main()
