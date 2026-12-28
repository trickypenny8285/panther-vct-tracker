"""The findings on the front page are fixed text. Every figure must be the one the study's result files give."""
import json
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent


def points(x, sign=False):
    return f"{100 * x:{'+' if sign else ''}.1f}"


def between(e, unit="rounds", n=None, sep="; ", sign=False):
    return f"{points(e['lo'])} to {points(e['hi'], sign and e['hi'] > 0)}{sep}{n or e['n']:,} {unit}"


class FrontPageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        page = (ROOT / "site" / "index.html").read_text()
        cls.all = json.loads((ROOT / "study" / "repeat.json").read_text())["all_years"]
        cls.claims = {c["id"]: c for c in json.loads((ROOT / "study" / "results.json").read_text())["claims"]}
        cls.page = page
        cls.text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", page))

    def test_opening_and_plant_bars(self):
        o, p = self.all["opening"], self.all["plants"]
        bars = re.findall(r'<div class="duel.*?width:([\d.]+)%.*?<b>([\d.]+)%</b><span class="range">(.*?)</span>', self.page)
        expected = [o["attack_with"], o["attack_without"], o["defense_with"], o["defense_without"],
                    p["win_with_behind"], p["win_without_behind"]]
        self.assertEqual(bars, [(points(e["rate"]), points(e["rate"]), between(e, sep=" · ")) for e in expected])
        lead = f"attackers who get it go on to win more often: {o['attack_with']['rate']:.0%} of rounds, against {o['defense_with']['rate']:.0%} for defenders"
        self.assertIn(lead, self.text)

    def test_every_pistol_round_in_the_chart_and_the_table(self):
        rounds = self.all["after_pistol"]
        rates = {r["round"]: {"est": r["est"] + 0.5, "lo": r["lo"] + 0.5, "hi": r["hi"] + 0.5, "n": r["n"]} for r in rounds}
        chart = re.findall(r'<li class="(up|down)[^"]*" style="--h:([\d.]+)" data-tip="Round (\d+): the pistol winner wins ([\d.]+)% \((.*?)\)"><b>(\d+)<', self.page)
        self.assertEqual(chart, [("up" if r["est"] > 0 else "down", points(abs(r["est"])), str(r["round"]),
                                  points(rates[r["round"]]["est"]), between(rates[r["round"]]),
                                  f"{100 * rates[r['round']]['est']:.0f}") for r in rounds])
        table = re.findall(r'<tr><td>(\d+)</td><td class="num">([\d.]+)%</td><td class="num">(.*?)</td><td class="num">([\d,]+)</td></tr>', self.page)
        self.assertEqual(table, [(str(k), points(r["est"]), f"{points(r['lo'])} to {points(r['hi'])}", f"{r['n']:,}")
                                 for k, r in rates.items()])
        for k in (2, 3, 4):
            self.assertIn(f"{100 * rates[k]['est']:.0f}% ({between(rates[k])})", re.sub(r"% of the time", "%", self.text))
        self.assertTrue(all(abs(r["est"]) < 0.02 for r in rounds if r["round"] >= 5))  # "under 2 points"

    def test_effects_in_points(self):
        edge, saving, one = self.all["opening"]["edge"], self.all["saving"]["per_survivor_loser_had_rifles"], self.all["momentum"]["1"]
        self.assertIn(f"swings the round by {100 * edge['est']:.0f} points ({between(edge)})", self.text)
        self.assertIn(f"{points(saving['est'], True)} points in the next round for each player who survives ({between(saving)})", self.text)
        # Rounds 4 to 12 of each half: nine chances to follow up a win.
        self.assertIn(f"{points(one['est'], True)} points compared with the same results in random order "
                      f"({between(one, n=9 * one['halves'])})", self.text)

    def test_what_did_not_hold_up(self):
        for claim, unit, count in (("orbs", "rounds", "held_n"), ("two-or-more-initiators", "rounds", "held_rounds"),
                                   ("no-sentinel", "rounds", "held_rounds"), ("comeback-side", "maps", "held_n")):
            c = self.claims[claim]
            self.assertFalse(c["held_up"])
            e = {"lo": c["held_lo"], "hi": c["held_hi"], "n": int(c[count])}
            self.assertIn(f"({between(e, unit, sign=True)})", self.text)
            self.assertIn(f"{points(c['held_est'], True)} points", self.text)

    def test_totals(self):
        self.assertEqual(set(re.findall(r"from ([\d,]+) rounds", self.page)), {f"{self.all['rounds']:,}"})
        self.assertIn(f"Rates combine {self.all['maps']:,} maps", self.text)
        self.assertEqual((len(self.claims), sum(c["held_up"] for c in self.claims.values())), (30, 13))

    def test_findings_shown_as_holding_did_so_in_every_year(self):
        repeat = json.loads((ROOT / "study" / "repeat.json").read_text())
        overall = {c["id"]: c["overall"] for c in repeat["claims"]}
        for claim in ("pistol-r2", "pistol-r3", "pistol-r4", "pistol-late", "opening", "opening-side", "plant-behind",
                      "save-guns", "streak-1"):
            self.assertEqual(overall[claim], "holds in every year", claim)
            self.assertGreater(repeat["patches"][claim]["p_holm"], 0.05, claim)  # "none depended on the patch"


if __name__ == "__main__":
    unittest.main()
