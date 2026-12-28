"""Run the 2026 study's own claims on earlier years (PLAN-YEARS.md, part two).

    python -m study.repeat tables SERIES_JSON RAW_DIR WORK_DIR   split the saved records into one table folder per year
    python -m study.repeat test WORK_DIR                         write study/repeat.json

RAW_DIR holds the win-probability work's saved GRID answers. They lack the team totals of weapon kills, which are
added up from the players here. Nothing in WORK_DIR may be committed.
"""
from __future__ import annotations

import os

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")  # one year per process already uses every core

import collections
import concurrent.futures
import gzip
import json
import pathlib
import sys

import numpy as np
import pandas as pd
from scipy.stats import chi2

from . import build, questions as q
from .claims import claim_list, opening_side_difference
from .frame import load
from .stats import holm

YEARS = [2022, 2023, 2024, 2025, 2026]
OUT = pathlib.Path(__file__).with_name("repeat.json")
MAP_COUNTS = {"pistol-extra", "comeback-side"}


def convert(state: dict) -> dict:
    """The saved answer in the shape build.py reads."""
    for game in state["games"]:
        game.setdefault("titleVersion", None)
        for seg in game["segments"]:
            for t in seg["teams"]:
                kills = collections.Counter()
                for p in t["players"]:
                    for w in p.get("weaponKills") or []:
                        kills[w["weaponName"]] += w["count"]
                    p.setdefault("firstKill", False)
                    p["objectives"] = p.get("objectives") or []
                t["weaponKills"] = [{"weaponName": k, "count": n} for k, n in kills.items()]
                t["firstKill"] = bool(t.get("firstKill"))
                t["objectives"] = t.get("objectives") or []
    return state


def tables(year: int, listing: pathlib.Path, raw: pathlib.Path, work: pathlib.Path) -> str:
    folder = work / str(year)
    (folder / "series").mkdir(parents=True, exist_ok=True)
    nodes = [n for n in json.loads(listing.read_text())
             if n["startTimeScheduled"].startswith(str(year)) and (raw / f"{n['id']}.json.gz").exists()]
    (folder / "list.json").write_text(json.dumps(nodes))
    for n in nodes:
        state = convert(json.loads(gzip.decompress((raw / f"{n['id']}.json.gz").read_bytes())))
        (folder / "series" / f"{n['id']}.json.gz").write_bytes(gzip.compress(json.dumps(state).encode(), 1))
    rounds, team_maps, players, skipped, _ = build.build(folder)
    for name, table in (("rounds", rounds), ("team_maps", team_maps), ("players", players)):
        table.to_csv(folder / f"{name}.csv.gz", index=False, compression={"method": "gzip", "compresslevel": 1})
    summary = {"series": int(rounds.series.nunique()), "maps": int(rounds.game.nunique()), "rounds": len(rounds),
               "with_opening": int((rounds.a_fk + rounds.d_fk > 0).sum()), "left_out": dict(skipped)}
    (folder / "summary.json").write_text(json.dumps(summary))
    return f"{year}: {summary}"


def label(claim: dict, e: dict, holm_p: float | None, size: float) -> str:
    rounds = e.get("rounds") or e["n"]
    if claim["id"] != "agents-all" and rounds < (60 if claim["id"] in MAP_COUNTS else 1000) or claim["id"] != "agents-all" and e.get("series", 99) < 20:
        return "too few"
    if claim["expect"] in "+-":
        sign = 1 if claim["expect"] == "+" else -1
        if e["est"] * sign > 0 and holm_p < 0.05:
            return "holds"
        se = (e["hi"] - e["lo"]) / 3.92
        return "unclear" if se > abs(size) / 2.8 else "fails"
    bound = float(claim["expect"])
    if -bound < e["lo"] and e["hi"] < bound:
        return "holds"
    return "fails" if e["lo"] > bound or e["hi"] < -bound else "unclear"


def extra(f):
    """A table for the report, or None in years where GRID didn't record what it needs."""
    try:
        return f()
    except ValueError:
        return None


def test_year(year: int, work: pathlib.Path, explored) -> dict:
    data = load(work / str(year))
    published = {c["id"]: c for c in json.loads(OUT.with_name("results.json").read_text())["claims"]}
    # The agent pattern is judged on all matches here, so tell its test that nothing was used to explore.
    data[1]["holdout"] = True
    claims, found = [c for c in claim_list(explored) if c["id"] in published], {}
    for c in claims:
        try:
            e = c["test"](*data)
        except (KeyError, IndexError, ValueError, ZeroDivisionError, np.linalg.LinAlgError):
            continue  # that map, agent or field doesn't exist in this year
        if e.get("est") is not None and np.isfinite([e["est"], e["lo"], e["hi"]]).all() and e["hi"] > e["lo"]:
            found[c["id"]] = {k: e[k] for k in ("est", "lo", "hi", "p", "n", "series", "rounds") if k in e}
    signed = [c["id"] for c in claims if c["expect"] in "+-" and c["id"] in found]
    fixed = dict(zip(signed, holm([found[i]["p"] for i in signed])))
    for c in claims:
        if c["id"] in found:
            size = published[c["id"]]["explore_est"] or published[c["id"]]["held_est"]
            found[c["id"]].update(p_holm=fixed.get(c["id"]), verdict=label(c, found[c["id"]], fixed.get(c["id"]), size))
    R, T, _ = data
    return {"claims": found, "basics": extra(lambda: q.basics(R, T)), "early": q.early_rounds(R, T), "after_pistol": q.after_pistol(R).to_dict("records"),
            "comebacks": q.comebacks(T).query("second_side == 'all'").to_dict("records"),
            "pistol_worth": q.pistol_worth(R), "saving": extra(lambda: q.saving(R)),
            "data": json.loads((work / str(year) / "summary.json").read_text())}


def series_of(R):
    return R.series.nunique()


PER_PATCH = ["pistol-r2", "pistol-r3", "pistol-r4", "pistol-late", "opening", "opening-side", "plant-behind", "save-guns", "streak-1"]


def by_patch(work: pathlib.Path, explored) -> dict:
    """Each finding that held up, patch by patch, and whether patches differ by more than luck (Cochran's Q)."""
    R = pd.concat([load(work / str(y))[0] for y in YEARS])
    tests = {c["id"]: c["test"] for c in claim_list(explored) if c["id"] in PER_PATCH}
    out = {i: {"patches": {}} for i in PER_PATCH}
    for patch, d in R.dropna(subset=["patch"]).groupby("patch"):
        if series_of(d) < 20:
            continue
        for i, test in tests.items():
            try:
                e = test(d, None, None)
            except ValueError:
                continue
            if e["n"] >= 300 and (e["hi"] - e["lo"]) / 2 <= 0.05 and series_of(d) >= 20:
                out[i]["patches"][patch] = {k: e[k] for k in ("est", "lo", "hi", "n")}
    p = []
    for v in out.values():
        est = np.array([e["est"] for e in v["patches"].values()])
        w = np.array([(3.92 / (e["hi"] - e["lo"])) ** 2 for e in v["patches"].values()])
        Q, df = (w * (est - (w * est).sum() / w.sum()) ** 2).sum(), len(est) - 1
        v.update(q=Q, p=float(chi2.sf(Q, df)), real_sd=float(np.sqrt(max(0, (Q - df) / (w.sum() - (w**2).sum() / w.sum())))))
        p.append(v["p"])
    for v, fixed in zip(out.values(), holm(p)):
        v["p_holm"] = fixed
    return out


def all_years(work: pathlib.Path) -> dict:
    """The plain rates over every year together, for the site's front page."""
    parts = [load(work / str(y)) for y in YEARS]
    R, T = (pd.concat([x[i] for x in parts], ignore_index=True) for i in (0, 1))
    p = q.plants(R)
    return {"series": series_of(R), "maps": R.game.nunique(), "rounds": len(R), "basics": q.basics(R, T), "early": q.early_rounds(R, T),
            "after_pistol": q.after_pistol(R).to_dict("records"), "pistol_worth": q.pistol_worth(R), "opening": q.opening(R),
            "plants": {k: p[k] for k in ("win_with_behind", "win_without_behind", "win_with_ahead", "win_without_ahead", "edge_behind")},
            "opening_side": opening_side_difference(R, T, None), "momentum": q.momentum(R),
            "saving": q.saving(R), "comebacks": q.comebacks(T).query("second_side == 'all'").to_dict("records")}


def overall(claim: dict, years: dict[str, str]) -> str:
    enough = {y: v for y, v in years.items() if v != "too few"}
    if not claim["held_up"]:
        return "not confirmed in 2026"
    if enough and set(enough.values()) == {"holds"}:
        return "holds in every year"
    missed = [y for y, v in enough.items() if v != "holds"]
    return "misses in " + ", ".join(missed) if missed else "2026 only"


def main() -> None:
    if sys.argv[1] == "tables":
        listing, raw, work = map(pathlib.Path, sys.argv[2:5])
        with concurrent.futures.ProcessPoolExecutor(4) as pool:
            for line in pool.map(tables, YEARS[::-1], [listing] * 5, [raw] * 5, [work] * 5):
                print(line)
        return
    work = pathlib.Path(sys.argv[2])
    T = load(work / "2026")[1]
    explored = q.agent_map(T[~T.holdout])
    with concurrent.futures.ProcessPoolExecutor(4) as pool:
        years = dict(zip(map(str, YEARS[::-1]), pool.map(test_year, YEARS[::-1], [work] * 5, [explored] * 5)))
        patches, together = pool.submit(by_patch, work, explored), pool.submit(all_years, work)
        patches, together = patches.result(), together.result()
    years = dict(sorted(years.items()))
    years["2026"]["claims"].pop("agents-all")  # it would be predicting itself
    published = json.loads(OUT.with_name("results.json").read_text())["claims"]
    out = {"check_2026": years.pop("2026"), "years": years, "claims": [], "patches": patches, "all_years": together}
    for c in published:
        verdicts = {y: v["claims"].get(c["id"], {}).get("verdict", "too few") for y, v in years.items()}
        out["claims"].append({"id": c["id"], "claim": c["claim"], "verdicts": verdicts, "overall": overall(c, verdicts)})
    OUT.write_text(json.dumps(out, indent=1, default=float) + "\n")


if __name__ == "__main__":
    main()
