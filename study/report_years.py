"""Print the tables of the 2022 to 2025 report from study/years.json, as Markdown. Thin figures are left out."""
import json
import pathlib

from .years import MAP_LEVEL, enough

LABEL = {"pistol_next": "Winning the pistol: rounds 2 and 3, above 50%", "opening": "Opening kill, attack win rate with it minus without",
         "plant_behind": "Planting after losing the opening duel", "saving": "Each player saved in a lost round",
         "agents": "Ten clearest agent-map picks, held-back maps", "orbs": "More ult orbs, next three rounds, above 50%",
         "pistol_late": "Winning the pistol: rounds 5 to 12, above 50%", "momentum": "Streak of three or more against a shorter one",
         "two_duelists": "Two or more duelists", "two_controllers": "Two or more controllers", "no_sentinel": "No sentinel"}


def cell(e):
    return f"{e['effect']:+.1f} ({e['low']:+.1f} to {e['high']:+.1f})" if enough(e) else "left out"


def main():
    d = json.loads(pathlib.Path(__file__).with_name("years.json").read_text())
    print("| Finding | Year | All matches | Rounds | Held-back matches | Rounds | Verdict |\n|---|---|---|---|---|---|---|")
    for n, label in LABEL.items():
        for y, v in d["claims"][n]["years"].items():
            if enough(v["all"]):
                h, unit = v["held"], " maps" if n in MAP_LEVEL else ""
                held = (cell(h), f"{h['n']:,}{unit}") if enough(h) else ("left out", "")
                first = ("chosen on the rest", "") if n == "agents" else (cell(v["all"]), f"{v['all']['n']:,}{unit}")
                print(f"| {label} | {y} | {first[0]} | {first[1]} | {held[0]} | {held[1]} | {v['verdict']} |")
    print("\n| Finding | Patches | Lowest to highest | Real spread between patches | Chance of this much by luck, corrected |\n|---|---|---|---|---|")
    for n, label in LABEL.items():
        c, s = d["claims"][n], d["claims"][n]["patch_spread"]
        if s:
            e = [p["effect"] for p in c["patches"].values()]
            print(f"| {label} | {s['groups']} | {min(e):+.1f} to {max(e):+.1f} | {s['true_sd']:.1f} points | {min(s['p_holm'], 1):.0%} |")
    print("\n| Habit | Year | Teams | Rounds | Odd and even maps agree | Goes with strength in other matches |\n|---|---|---|---|---|---|")
    for y, hs in d["habits"].items():
        for h, v in hs.items():
            f = lambda x: f"{x[0]:.2f} ({x[1]:.2f} to {x[2]:.2f})"
            print(f"| {h} | {y} | {v['teams']} | {v['rounds']:,} | {f(v['repeat'])} | {f(v['strength'])} |")
    print("\n| Half-time score | Maps | Comeback wins | Coin-flip rounds |\n|---|---|---|---|")
    for c in d["comebacks"]["all"]:
        print(f"| {c['score']} | {c['maps']:,} | {c['rate']:.1f}% ({c['low']:.1f} to {c['high']:.1f}) | {c['coin']:.1f}% |")


if __name__ == "__main__":
    main()
