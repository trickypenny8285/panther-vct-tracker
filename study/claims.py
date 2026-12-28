"""The claims, written down from the exploring part, then judged once on the held-back part.

    python -m study.claims TABLES_DIR            exploring part only
    python -m study.claims TABLES_DIR --final    also the held-back part (the one look)

Each claim has a direction: "+" or "-" (the effect exists), or a bound (no effect larger than it).
"""
from __future__ import annotations

import pathlib
import sys

import numpy as np
import pandas as pd

from . import questions as q
from .frame import load
from .stats import holm, ols


def pistol_round(k):
    def f(R, T, P):
        t = q.after_pistol(R).set_index("round").loc[k]
        return t[["est", "lo", "hi", "p", "n"]].to_dict()
    return f


def late_pistol_edge(R, T, P):
    d = R[(R.in_half >= 5) & R.pistol_s.notna()]
    return q.effect(ols(d.a_won, [d.pistol_s, d.gap], d.series, absorb=d["map"] + d.in_half.astype(str)))


def opening_side_difference(R, T, P):
    """How much more often attackers convert the opening kill than defenders do."""
    d = R[R.fk != 0]
    won = np.where(d.fk == 1, d.a_won, d.d_won)
    gap = np.where(d.fk == 1, d.gap, -d.gap)
    return q.effect(ols(won, [(d.fk == 1).astype(int), gap], d.series, absorb=d["map"]))


def agent_direction(explored: pd.DataFrame):
    """Do agent-map edges found in one part predict the other? Slope of held-back on explored edges."""
    def f(R, T, P):
        if not T.holdout.any():
            return {}  # the exploring part can't test itself
        now = q.agent_map(T, least=15)
        both = explored.merge(now, on=["map", "agent"], suffixes=("_was", ""))
        w = np.sqrt(1 / both.se**2)
        # Agents on one map share the same games, so each map is one cluster.
        return q.effect(ols(both.est * w, [both.est_was * w], both["map"], intercept=False))
    return f


def one_agent(m, agent):
    def f(R, T, P):
        t = q.agent_map(T[T["map"] == m], least=15).set_index("agent")
        return {**t.loc[agent, ["est", "lo", "hi", "p"]].to_dict(), "n": int(t.loc[agent, "maps_that_differ"]), "rounds": int(t.loc[agent, "rounds"])}
    return f


def after_wins(k):
    """The next round after k wins in a row, against the same results in random order."""
    def f(R, T, P):
        m = q.momentum(R)[k]
        return {**{x: m[x] for x in ("est", "lo", "hi", "p")}, "n": m["halves"] * 9}
    return f


def map_side(m):
    def f(R, T, P):
        d = q.by_map(R).set_index("map").loc[m]
        return {"est": d.attack - 0.5, "lo": d.lo - 0.5, "hi": d.hi - 0.5, "p": d.p, "n": int((R["map"] == m).sum())}
    return f


def claim_list(explored_agents: pd.DataFrame) -> list[dict]:
    c = []
    add = lambda id, expect, text, test: c.append({"id": id, "expect": expect, "text": text, "test": test})
    # Pistols
    add("pistol-r2", "+", "The pistol winner wins round 2 far more often than even", pistol_round(2))
    add("pistol-r3", "-", "The pistol winner loses round 3 more often than not", pistol_round(3))
    add("pistol-r4", "+", "The pistol winner is ahead again in round 4", pistol_round(4))
    add("pistol-late", "0.02", "From round 5 on, the pistol carries no edge above 2 points", late_pistol_edge)
    add("pistol-extra", "+", "A pistol win brings extra rounds later in the half", lambda R, T, P: q.pistol_worth(R)["extra_rounds"])
    add("bonus-kills", "+", "Each kill in a lost round 2 raises the chance of winning round 3", lambda R, T, P: q.bonus_round(R)["per_kill"])
    # Opening kill
    add("opening", "+", "The opening kill swings the round", lambda R, T, P: q.opening(R)["edge"])
    add("opening-side", "+", "Attackers convert a 5v4 more often than defenders", opening_side_difference)
    # Plants
    add("plant-behind", "+", "Attackers who lose the opening duel win far more with a plant than without", lambda R, T, P: q.plants(R)["edge_behind"])
    add("plant-loss", "+", "After a lost attack round, having planted is linked to winning the next one", lambda R, T, P: q.plant_in_a_loss(R)["edge"])
    # Saving and streaks
    add("save-guns", "+", "Each survivor of a lost gun round is linked to winning the next one", lambda R, T, P: q.saving(R)["per_survivor_loser_had_rifles"])
    add("streak-1", "+", "Winning a round is linked to winning the next one beyond team strength", after_wins(1))
    add("streak-3", "0.02", "Three wins in a row add nothing beyond team strength (under 2 points)", after_wins(3))
    # Team makeup
    for name, expect in (("two or more duelists", "0.02"), ("two or more controllers", "0.02"), ("no sentinel", "0.02"), ("two or more initiators", "-")):
        text = f"{name.capitalize()}: " + ("fewer rounds won than the other team's makeup" if expect == "-" else "no effect above 2 points of round share")
        add(name.replace(" ", "-"), expect, text, lambda R, T, P, name=name: {**(m := q.makeup(T)[name]), "n": m["maps_that_differ"]})
    # Agents: the pattern as a whole, then the six strongest picks after shrinking
    add("agents-all", "+", "Agent-by-map edges found in one part of the data predict the other part", agent_direction(explored_agents))
    top = explored_agents[explored_agents.p < 0.03].sort_values("shrunk")
    for r in pd.concat([top.head(3), top.tail(3)]).itertuples():
        add(f"{r.agent}-{r.map}", "+" if r.est > 0 else "-", f"{r.agent} on {r.map}: {'more' if r.est > 0 else 'fewer'} rounds won than without", one_agent(r.map, r.agent))
    # The rest
    for m, e in (("Abyss", "+"), ("Lotus", "+"), ("Ascent", "-")):
        add(f"side-{m}", e, f"{m} favors {'attack' if e == '+' else 'defense'}", map_side(m))
    add("comeback-side", "+", "Down 3-9 to 5-7 at half-time, attacking second wins more maps than defending second", lambda R, T, P: q.second_half_side(T))
    add("orbs", "+", "Taking more orbs than the other team is linked to winning the next round", lambda R, T, P: q.orbs(R)["round_plus_1"])
    add("after-opening", "+", "Play after the opening kill (closing 5v4s plus winning 4v5s) makes up more of the gap between good and weak teams than taking opening duels", lambda R, T, P: q.gap_between_good_and_bad(R)["after_minus_opening"])
    return c


def judge(claims: list[dict], tables, final) -> pd.DataFrame:
    rows = []
    for c in claims:
        row = {"id": c["id"], "claim": c["text"], "expect": c["expect"]}
        for label, part in (("explore", tables), ("held", final)):
            if part is not None:
                e = c["test"](*part)
                row.update({f"{label}_{k}": e.get(k) for k in ("est", "lo", "hi", "p", "n", "rounds")})
        rows.append(row)
    out = pd.DataFrame(rows)
    if final is not None:
        real = out.expect.isin(["+", "-"])
        out.loc[real, "held_p_holm"] = holm(out.held_p[real].tolist())

        def verdict(r):
            if r.expect in ("+", "-"):
                return bool(np.sign(r.held_est) == (1 if r.expect == "+" else -1) and r.held_p_holm < 0.05)
            bound = float(r.expect)
            return bool(-bound < r.held_lo and r.held_hi < bound)
        out["held_up"] = out.apply(verdict, axis=1)
    return out


def main() -> None:
    folder = pathlib.Path(sys.argv[1])
    tables = load(folder)
    explore = tuple(x[~x.holdout] for x in tables)
    held = tuple(x[x.holdout] for x in tables) if "--final" in sys.argv else None
    claims = claim_list(q.agent_map(explore[1]))
    out = judge(claims, explore, held)
    out.to_csv(folder / "claims.csv", index=False)
    pd.set_option("display.width", 250, "display.max_columns", 40, "display.precision", 4, "display.max_colwidth", 50)
    print(out.drop(columns="claim").to_string())


if __name__ == "__main__":
    main()
