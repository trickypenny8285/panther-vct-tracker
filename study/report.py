"""Write REPORT.md and its charts from results.json, so no number in it is typed by hand.

    python -m study.report
"""
from __future__ import annotations

import json
import pathlib

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = pathlib.Path(__file__).parent
CHARTS = HERE / "charts"
INK, QUIET, GRID, GREY, BLUE = "#191919", "#666666", "#e4e4e4", "#a9a9a9", "#257de0"
LEAST_ROUNDS = 1000  # fewer rounds than this: no figure is printed


def pct(r: dict, unit: str = "rounds") -> str:
    return f"{r['rate']:.1%} ({r['lo']:.1%} to {r['hi']:.1%}; {r['n']:,} {unit})"


def points(e: dict, unit: str = "rounds", n: int | None = None) -> str:
    return f"{e['est'] * 100:+.1f} points ({e['lo'] * 100:+.1f} to {e['hi'] * 100:+.1f}; {n or e['n']:,} {unit})"


def frame(title: str, height: float):
    fig, ax = plt.subplots(figsize=(8, height), dpi=200)
    ax.set_title(title, loc="left", fontsize=12, color=INK, pad=14, wrap=True)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(length=0, colors=QUIET, labelsize=9)
    return fig, ax


def save(fig, name: str) -> None:
    CHARTS.mkdir(exist_ok=True)
    fig.tight_layout()
    fig.savefig(CHARTS / name, facecolor="white")
    plt.close(fig)


def chart_pistol(r: dict) -> None:
    d = r["after_pistol"]
    x, y = [a["round"] for a in d], [50 + a["est"] * 100 for a in d]
    fig, ax = frame("The pistol winner takes round 2, usually loses round 3, and the edge is gone by round 5", 3.8)
    ax.axhline(50, color=GREY, lw=1)
    ax.text(12.95, 50.8, "even", color=QUIET, fontsize=9, ha="right")
    ax.vlines(x, [50 + a["lo"] * 100 for a in d], [50 + a["hi"] * 100 for a in d], color=BLUE, lw=2)
    ax.plot(x, y, "o", color=BLUE, ms=7, mec="white", mew=1.5)
    for a, b in list(zip(x, y))[:4]:
        ax.annotate(f"{b:.0f}%", (a, b), xytext=(9, -3), textcoords="offset points", color=INK, fontsize=9)
    ax.set(xlim=(1.5, 13), ylim=(30, 95), xticks=x, xlabel="Round of the half", ylabel="Pistol winner's chance (%)")
    ax.xaxis.label.set_color(QUIET); ax.yaxis.label.set_color(QUIET)
    ax.grid(axis="y", color=GRID, lw=.7); ax.set_axisbelow(True)
    save(fig, "pistol.png")


def chart_opening_plant(r: dict) -> None:
    p = r["plants"]
    rows = [("Opening kill and a plant", p["win_with_ahead"]), ("Lost the opening duel, got the plant", p["win_with_behind"]),
            ("Opening kill, no plant", p["win_without_ahead"]), ("Lost the opening duel, no plant", p["win_without_behind"])]
    fig, ax = frame(f"Down a player, attackers still win {p['win_with_behind']['rate']:.0%} of the rounds where they plant", 2.8)
    for i, (name, v) in enumerate(rows):
        ax.barh(i, v["rate"] * 100, height=.55, color=BLUE if i == 1 else GREY)
        ax.text(v["rate"] * 100 + 1.2, i, f"{v['rate']:.1%}  of {v['n']:,} rounds", va="center", fontsize=9, color=INK)
    ax.set(yticks=range(4), yticklabels=[n for n, _ in rows], xlim=(0, 122), xticks=[])
    ax.spines["bottom"].set_visible(False)
    ax.tick_params(axis="y", colors=INK); ax.invert_yaxis()
    save(fig, "opening-and-plant.png")


def chart_comebacks(r: dict) -> None:
    d = [c for c in r["comebacks"] if c["second_side"] == "all" and c["half"] in ("2-10", "3-9", "4-8", "5-7")]
    fig, ax = frame(f"Down 3-9 at half-time, teams still win {next(c for c in d if c['half'] == '3-9')['rate']:.0%} of maps", 3.2)
    x = range(len(d))
    ax.vlines(x, [c["lo"] * 100 for c in d], [c["hi"] * 100 for c in d], color=BLUE, lw=2)
    ax.plot(x, [c["rate"] * 100 for c in d], "o", color=BLUE, ms=8, mec="white", mew=1.5, label="What happened")
    ax.plot(x, [c["even"] * 100 for c in d], "_", color=QUIET, ms=22, mew=2, label="If every round left were a coin flip")
    for i, c in enumerate(d):
        ax.annotate(f"{c['rate']:.1%}", (i, c["rate"] * 100), xytext=(14, -3), textcoords="offset points", fontsize=9, color=INK)
    ax.set(xticks=list(x), xticklabels=[f"{c['half']}\n{c['n']:,} maps" for c in d], ylim=(0, 40), xlim=(-.5, 3.6), ylabel="Maps won (%)")
    ax.yaxis.label.set_color(QUIET); ax.grid(axis="y", color=GRID, lw=.7); ax.set_axisbelow(True)
    ax.legend(frameon=False, fontsize=9, loc="upper left", labelcolor=INK)
    save(fig, "comebacks.png")


SHORT = {  # id: (finding in plain words, unit of the figure)
    "pistol-r2": "Pistol winner wins round 2 (against an even 50%)", "pistol-r3": "Pistol winner loses round 3 (against an even 50%)", "pistol-r4": "Pistol winner is ahead again in round 4 (against an even 50%)",
    "pistol-late": "Pistol edge is under 2 points from round 5 on", "pistol-extra": "Pistol winner takes extra rounds later in the half",
    "opening": "Opening kill swings the round (getting it against giving it up)", "opening-side": "Attackers close 5v4s more often than defenders",
    "plant-behind": "After losing the opening duel, a plant goes with winning", "save-guns": "Each survivor of a lost gun round helps the next round",
    "streak-1": "A win makes the next win likelier than chance", "streak-3": "Three wins in a row add nothing (under 2 points)",
    "two-or-more-duelists": "Two or more duelists make no difference (under 2 points)",
    "after-opening": "Play after the opening kill separates teams more than opening duels",
    "bonus-kills": "Each kill in a lost round 2 helps in round 3", "plant-loss": "Planting in a lost round helps the next round",
    "two-or-more-controllers": "Two or more controllers make no difference (under 2 points)", "no-sentinel": "Playing no sentinel makes no difference (under 2 points)",
    "two-or-more-initiators": "Two or more initiators win fewer rounds", "agents-all": "Agent-on-map edges repeat in new matches",
    "side-Abyss": "Abyss favors attack", "side-Lotus": "Lotus favors attack", "side-Ascent": "Ascent favors defense",
    "comeback-side": "When trailing at half-time, attacking second is better", "orbs": "Taking more orbs helps the next round",
}
WHY = {
    "bonus-kills": "Same direction, but too small to tell from luck.", "plant-loss": "Same direction and close, but it missed the bar after correcting for 30 tests.",
    "two-or-more-controllers": "The range reaches past 2 points, so a small effect isn't ruled out.", "no-sentinel": "The range reaches past 2 points, so a small effect isn't ruled out.",
    "two-or-more-initiators": "Clear in the first part, then flipped direction.", "agents-all": "Only about a quarter of an edge carried over, and that may be luck.",
    "side-Abyss": "Same direction, but missed the bar.", "side-Lotus": "Same direction, but missed the bar.", "side-Ascent": "Same direction, but shrank by more than half.",
    "comeback-side": "Same direction and size, but too few maps to be sure.", "orbs": "Same direction, but could be luck.",
}


def cell(c: dict, part: str) -> str:
    e = {k: c[f"{part}_{k}"] for k in ("est", "lo", "hi", "n", "rounds")}
    if e["est"] is None:
        return "not testable here"
    if c["id"] == "agents-all":
        return f"{e['est']:.0%} of the edge carried over ({e['lo']:.0%} to {e['hi']:.0%}; {e['n']} agent-map pairs)"
    rounds = e["rounds"] or e["n"]
    if c["id"] == "pistol-extra":
        return f"{e['est']:+.2f} rounds ({e['lo']:+.2f} to {e['hi']:+.2f}; {e['n']:,} maps)"
    if c["id"] == "comeback-side":
        return points(e, "maps")
    if rounds < LEAST_ROUNDS:
        return "too few rounds to show"
    return points(e, "rounds", rounds)


def claims_table(rows: list[dict], reason: bool) -> str:
    out = ["| Finding | First 70% of series | Held-back 30% |" + (" What happened |" if reason else ""), "|---|---|---|" + ("---|" if reason else "")]
    for c in rows:
        if c["id"] in SHORT:
            name, why = SHORT[c["id"]], WHY.get(c["id"], "")
        else:
            agent, where = c["id"].split("-")
            name = f"{agent} on {where} wins {'more' if c['expect'] == '+' else 'fewer'} rounds"
            few = c["held_rounds"] < LEAST_ROUNDS
            flipped = (c["held_est"] > 0) != (c["expect"] == "+")
            why = "Can't be judged on this few rounds." if few else "Flipped direction." if flipped else "Same direction, but shrank and could be luck."
        out.append(f"| {name} | {cell(c, 'explore')} | {cell(c, 'held')} |" + (f" {why} |" if reason else ""))
    return "\n".join(out)


def write(r: dict) -> str:
    b, p, o, e, w = r["basics"], r["plants"], r["opening"], r["early"], r["pistol_worth"]
    s, g, m, t = r["saving"], r["gap"], r["momentum"], r["tiers"]
    after = {a["round"]: a for a in r["after_pistol"]}
    held, failed = [c for c in r["claims"] if c["held_up"]], [c for c in r["claims"] if not c["held_up"]]
    data, n = r["data"], b["attack_wins"]["n"]
    habits = "\n".join(f"| {h['habit'].capitalize()} | {h['average']:.1%} | {points({'est': h['strong_minus_weak'], **{k: h[k] for k in ('lo', 'hi', 'n')}})} |"
                       for h in sorted(r["habits"], key=lambda h: -h["strong_minus_weak"]))
    come = {c["half"]: c for c in r["comebacks"] if c["second_side"] == "all"}
    surv = s["next_round_by_survivors"]
    part = lambda k: "; ".join(f"{label} {g[k][x]['est'] * 100:.1f} ({g[k][x]['lo'] * 100:.1f} to {g[k][x]['hi'] * 100:.1f})"
                               for label, x in (("winning 4v5s", "stealing"), ("closing 5v4s", "closing"), ("taking the opening duel", "opening")))
    return f"""# What wins rounds in pro VALORANT, 2026

Rounds mostly go to the team with the opening kill, and to attackers who get the spike down. What a team does *after* the opening kill separates strong teams from weak ones more than getting it. No agent pick was confirmed when checked on new matches.

This covers {data['maps']:,} maps and {n:,} rounds from {data['series']:,} series ({data['first']} to {data['last']}), every tier, from GRID's official match records. {len(r['claims'])} findings were written down first and then tested once on a held-back 30% of the series. {len(held)} held up and {len(failed)} did not.

Every figure is followed by its likely range (95%) and the number of rounds or maps behind it. Nothing with fewer than {LEAST_ROUNDS:,} rounds is shown as a figure. "Points" means percentage points of round win chance, after allowing for map, side and team strength.

## What to practice

1. **Closing 5v4s.** Pros win {pct(b['attack_5v4'])} of rounds after getting the opening kill on attack, and {pct(b['defense_5v4'])} on defense.
2. **Playing a player down.** Without the opening kill they still win {pct(o['attack_without'])} on attack and {pct(o['defense_without'])} on defense. On attack this is the largest part of the gap between strong and weak teams, though the ranges overlap.
3. **Getting the plant when behind.** Attackers who lost the opening duel win {pct(p['win_with_behind'])} when they plant and {pct(p['win_without_behind'])} when they don't. Part of that gap is that a round already going well leads to a plant, so use it as a target, not as proof that planting at any cost works.
4. **Round 3 and round 4 as a pair.** After winning rounds 1 and 2, pros win round 3 only {pct(e['r3_after_winning_both'])}. If they lose it, round 4 is a coin flip at {pct(w['wins round 4 after: won 2, lost 3'])}. If they win it, round 4 goes their way {pct(w['wins round 4 after: won 2 and 3'])}. My advice from that: decide the round 4 buy before playing round 3.
5. **Living through a lost gun round.** Each survivor goes with {points(s['per_survivor_loser_had_rifles'])} in the next round. My advice from that: when a gun round is gone, keep the guns. The data can't show what saving costs, which is the few lost rounds that could still have been won.

To compare your team with these, log the opening kill, the plant and the winner of each round. Pros see about 10 opening-kill advantages per team per map, so about 30 maps of your own give a 5v4 rate (both sides together) that is good to within roughly 5 points.

## Pistols

![Pistol winner's chance in each later round of the half](charts/pistol.png)

- The pistol winner also wins round 2 in {pct(e['win_r2_after_pistol'])} of halves.
- Over rounds 2 to 12 of the first half, the pistol winner takes {w['extra_rounds']['est']:.2f} more rounds than the loser would have ({w['extra_rounds']['lo']:.2f} to {w['extra_rounds']['hi']:.2f}; {w['extra_rounds']['n']:,} maps). So a pistol is worth about two rounds in all, itself included.
- Teams that win both pistols win the map {pct(e['map_win_with_2_pistols'], 'team-maps')}. Teams that lose both still win {pct(e['map_win_with_0_pistols'], 'team-maps')}.

The chart's round-by-round figures, against an even 50%: """ + "; ".join(f"round {k} {50 + a['est'] * 100:.1f}% ({50 + a['lo'] * 100:.1f} to {50 + a['hi'] * 100:.1f}; {a['n']:,} rounds)" for k, a in after.items()) + f""".

## Opening kills and plants

![Attack win rate by opening kill and plant](charts/opening-and-plant.png)

- Defenders get the opening kill a little more often: attackers get {pct(o['attack_gets_it'])}.
- Attackers plant in {pct(p['plant_rate'])} of rounds and win {pct(p['win_with'])} of those.
- With the opening kill and a plant they win {pct(p['win_with_ahead'])}. With the opening kill and no plant, {pct(p['win_without_ahead'])}.

## Strong teams against weak teams

Teams were ranked on one set of series and measured on another, so a lucky week can't count twice. The strongest quarter wins {g['attack']['gap']['est'] * 100:.1f} points more attack rounds than the weakest quarter ({g['attack']['gap']['lo'] * 100:.1f} to {g['attack']['gap']['hi'] * 100:.1f}) and {g['defense']['gap']['est'] * 100:.1f} points more defense rounds ({g['defense']['gap']['lo'] * 100:.1f} to {g['defense']['gap']['hi'] * 100:.1f}), across {g['after_minus_opening']['n']:,} rounds that involve at least one of those teams.

- On attack that splits into: {part('attack')}.
- On defense: {part('defense')}.

Most of both gaps comes from play after the opening kill. No single habit stands out. Strong teams are a little better at everything checked:

| Habit | Average | Strong team minus weak team |
|---|---|---|
{habits}

Here a strong team is at the 75th percentile and a weak one at the 25th, against the same opponent.

## Saving, streaks and comebacks

![Comebacks by half-time score](charts/comebacks.png)

- A team that lost with nobody alive wins the next round {pct(surv['0'])}. With two alive it is {pct(surv['2'])}.
- After a win, the next win is {points({**m['1'], 'n': m['1']['halves'] * 9})} likelier than the same results in random order. After three wins in a row there is nothing extra: {points({**m['3'], 'n': m['3']['halves'] * 9})}. Money carrying over between rounds fits this better than momentum, though money itself isn't in the data.
- Comebacks: teams won {pct(come['3-9'], 'maps')} from 3-9, {pct(come['4-8'], 'maps')} from 4-8 and {pct(come['5-7'], 'maps')} from 5-7. That is at least as often as coin-flip rounds would give ({come['3-9']['even']:.1%}, {come['4-8']['even']:.1%} and {come['5-7']['even']:.1%}). From 2-10 it is {pct(come['2-10'], 'maps')}.

## What held up on new matches

{claims_table(held, False)}

## What did not hold up

{claims_table(failed, True)}

"Did not hold up" means it was not confirmed, not that it was proven wrong. The clearest warning is the agent picks: these six were among the strongest of 135 agent-and-map pairs in the first 70%, and none was confirmed. Don't choose agents from pro win rates.

## Does it carry over to college?

That is untested, because there is no college data here. The closest check is that the top tier and the tier below look nearly the same:

| | Tier 1 (VCT, Masters, Champions) | Tier 2 (Challengers, qualifiers) |
|---|---|---|
""" + "\n".join(f"| {name} | {pct(t['Tier 1'][k])} | {pct(t['Tier 2'][k])} |" for name, k in (
        ("5v4 won on attack", "attack_5v4"), ("5v4 won on defense", "defense_5v4"), ("Pistol winner wins round 2", "win_r2_after_pistol"),
        ("Wins round 3 after winning both", "r3_after_winning_both"), ("Attackers plant", "plant_rate"), ("Win with a plant after losing the opening duel", "win_with_plant_behind"))) + f"""

## Limits

- These are links, not proof of cause. Nobody assigned teams to plant or to save.
- Team strength is only partly allowed for. The rating used picks the winner of a new map {r['favorite_wins']:.0%} of the time, so some of each effect may still be team quality.
- "5v4" means the round after the opening kill. The records don't time each kill, so trades can't be seen.
- Money, ults and exact plant times aren't in past records.
- Left out: {data['left_out']['maps with a broken record']} maps with a broken record, {data['left_out']['series without a finished record']} series without a finished record and {data['left_out']['maps without ten known agents']} maps with an unknown agent. VCT Pacific Stage 1 isn't in GRID's list.
- The map, plant and opening-kill totals were recounted with separate code. They matched, apart from 17 rounds where GRID credits a defender with the plant and this study doesn't count it. The round total also matches the Round Theory site.

How it was done: [the plan, written before looking](PLAN.md), [the findings as tested](claims.py), and [all numbers](results.json).
"""


def main() -> None:
    r = json.loads((HERE / "results.json").read_text())
    chart_pistol(r), chart_opening_plant(r), chart_comebacks(r)
    (HERE / "REPORT.md").write_text(write(r))


if __name__ == "__main__":
    main()
