"""The question page, on made-up matches: build.py packs them, and the answers must equal separate counts."""
import gzip
import json
import pathlib
import random
import shutil
import subprocess
import tempfile
import unittest

from ask import build, check

AGENTS = ["Jett", "Omen", "Sova", "Killjoy", "Viper", "Raze", "Fade"]


def fake_map(rng, teams, number):
    """One finished map by the rules of the game, with random winners."""
    squad = {t: [{"id": f"{t}{i}", "name": f"handle{t}{i}", "character": {"name": a.lower()}} for i, a in enumerate(rng.sample(AGENTS, 5))] for t in teams}
    score, rounds, no = dict.fromkeys(teams, 0), [], 0
    while not (max(score.values()) >= 13 and abs(score[teams[0]] - score[teams[1]]) >= 2):
        no += 1
        swap = no > 12 if no <= 24 else no % 2 == 0
        atk = teams[1] if swap else teams[0]
        win, first, plant = rng.choice(teams), rng.choice(teams), rng.random() < .6
        score[win] += 1
        how = rng.choice(["bombExploded", "opponentEliminated"]) if win == atk else rng.choice(["bombDefused", "opponentEliminated"] if plant else ["timeExpired", "opponentEliminated"])
        plant = plant or how == "bombExploded"
        rounds.append({"sequenceNumber": no, "type": "round", "teams": [{
            "id": t, "side": "attacker" if t == atk else "defender", "won": t == win, "firstKill": t == first, "winType": how if t == win else "",
            "objectives": [{"type": "plantBomb", "completionCount": 1}] if plant and t == atk else [{"type": "defuseBomb", "completionCount": 1}] if how == "bombDefused" and t == win else [],
            "players": [{"id": p["id"], "kills": rng.randint(0, 2), "deaths": 0, "killAssistsGiven": 0, "firstKill": t == first and i == 0,
                         "alive": rng.random() < .5, "objectives": []} for i, p in enumerate(squad[t])]} for t in teams]})
    return {"id": f"g{number}", "sequenceNumber": 1, "finished": True, "map": {"name": rng.choice(["lotus", "haven"])}, "titleVersion": {"name": "12.00"},
            "teams": [{"id": t, "name": f"Squad {t}", "won": score[t] == max(score.values()), "score": score[t], "players": squad[t]} for t in teams], "segments": rounds}


@unittest.skipIf(shutil.which("node") is None, "needs Node")
class AskTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        raw = pathlib.Path(cls.tmp.name) / "raw"
        (raw / "series").mkdir(parents=True)
        rng, listing = random.Random(4), []
        for i in range(150):
            teams = [f"t{x}" for x in rng.sample(range(12), 2)]
            g = fake_map(rng, teams, i)
            listing.append({"id": str(i), "startTimeScheduled": "2026-02-01T00:00:00Z", "tournament": {"name": "VCT EMEA - Test cup"}})
            s = {"finished": True, "format": "best-of-1", "games": [g], "teams": [{**t, "score": int(t["won"])} for t in g["teams"]]}
            (raw / "series" / f"{i}.json.gz").write_bytes(gzip.compress(json.dumps(s).encode()))
        for n in listing:
            n["tournament"]["name"] = "VCT EMEA - Kickoff 2026"
        (raw / "list.json").write_text(json.dumps(listing))
        cls.data = pathlib.Path(cls.tmp.name) / "data.json"
        cls.data.write_text(json.dumps(build.build(raw)))
        cls.maps, _ = check.read(raw)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def ask(self, *texts):
        out = subprocess.run(["node", "-e", check.NODE, str(check.HERE.resolve()), str(self.data)], input=json.dumps(texts),
                             capture_output=True, text=True, check=True).stdout
        return json.loads(out)

    def test_answers_equal_separate_counts(self):
        M = self.maps
        self.assertEqual(len(M), 150)
        R = [(m, r) for m in M for r in m.rounds]
        halves = [(m, t, h) for m in M for t in m.teams for h in (0, 12)]
        want = {
            "attack win rate on Lotus": [check.share(r.win == r.atk for m, r in R if m.name == "Lotus")],
            "4v5 win rate on defense": [check.share(r.win == r.dfn for m, r in R if r.first == r.atk)],
            "retake win rate": [check.share(r.win == r.dfn for m, r in R if r.plant)],
            "how often do teams win the map after losing both pistols": [
                check.share(m.won == t for m in M for t in m.teams if m.rounds[0].win != t and m.rounds[12].win != t)],
            # three readings; the second once lost every half with exactly nine later wins
            "how often do teams win after winning pistol": [
                check.share(m.rounds[h + 1].win == t for m, t, h in halves if m.rounds[h].win == t and len(m.rounds) > h + 1),
                check.share(r.win == t for m, t, h in halves if m.rounds[h].win == t for r in m.rounds[h + 1:h + 12]),
                check.share(m.won == t for m, t, h in halves if m.rounds[h].win == t)],
        }
        for (text, expected), got in zip(want.items(), self.ask(*want)):
            with self.subTest(text):
                self.assertTrue(got["ok"], got)
                self.assertEqual([(a["n"], a["y"]) for a in got["answers"]], expected)

    def test_refuses_what_it_does_not_know(self):
        for text, got in zip(check.REFUSE, self.ask(*check.REFUSE)):
            with self.subTest(text):
                self.assertTrue(not got["ok"] or all(a["small"] or a["value"] == "50%" for a in got["answers"]), got)

    def test_condition_and_result_are_not_swapped(self):
        a, b = self.ask("how often is the spike planted when defenders get first blood", "how often do defenders get first blood when the spike is planted")
        self.assertIn("had the spike planted against them", a["answers"][0]["text"].split("opening kill")[1])
        self.assertIn("got the opening kill", b["answers"][0]["text"].split("against them")[1])

    def test_small_samples_show_no_figure(self):
        got = self.ask("Squad t1 pistol win rate on Lotus")[0]
        self.assertTrue(got["answers"][0]["small"])
        self.assertNotIn("%", got["answers"][0]["text"])

    def test_public_copy_gives_away_no_small_counts(self):
        code = ("const fs=require('fs'),d=process.argv[1],{load}=require(d+'/engine.js'),{vocabulary}=require(d+'/parse.js'),{ask}=require(d+'/answer.js'),"
                "{publish}=require(d+'/public/publish.js'),db=load(JSON.parse(fs.readFileSync(process.argv[2]))),v=vocabulary(db.d);"
                "console.log(JSON.stringify(JSON.parse(fs.readFileSync(0)).map(q=>publish(ask(db,v,q)))))")
        texts = ["Squad t1 pistol win rate on Lotus", "how many maps did Squad t1 play against Squad t2", "attack win rate on Lotus"]
        out = subprocess.run(["node", "-e", code, str(check.HERE.resolve()), str(self.data)], input=json.dumps(texts), capture_output=True, text=True, check=True).stdout
        small, count, full = (a["answers"][0] for a in json.loads(out))
        self.assertNotIn("gives", small)
        self.assertNotIn("value", small)
        self.assertNotIn("value", count)
        self.assertIn("%", full["value"])
        self.assertFalse({"n", "y", "series", "queries"} & set(full))


if __name__ == "__main__":
    unittest.main()
