"""Check the question page against answers worked out separately.

    python -m ask.check RAW_DIR DATA_JSON

Everything here starts again from GRID's raw records and shares no code with build.py, engine.js or
the tracker. Each question has its answer written by hand as a small loop, from what the English
means. The second list holds questions that must be refused. Needs Node. Prints totals only.
"""
from __future__ import annotations

import collections
import gzip
import json
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).parent


class Round:
    __slots__ = "no atk dfn win first plant how alive".split()


class Map:
    __slots__ = "series name date event teams names agents won rounds players patch".split()

    def other(self, t):
        return next(x for x in self.teams if x != t)

    def score(self, t, upto=99):
        return sum(r.win == t for r in self.rounds if r.no <= upto)


def read(raw: pathlib.Path):
    maps, series = [], []
    for node in json.loads((raw / "list.json").read_text()):
        event = node["tournament"]["name"]
        if any(w in event.lower() for w in ("grid-test", "sandbox", "showmatch")):
            continue
        s = json.loads(gzip.open(raw / "series" / f"{node['id']}.json.gz").read())
        if not s or not s["finished"]:
            continue
        date, seen = node["startTimeScheduled"][:10], []
        series.append((node["id"], s, event, date))
        for g in s["games"]:
            if not g["finished"] or not g["map"]:
                continue
            m = Map()
            m.series, m.name, m.date, m.event = node["id"], g["map"]["name"].capitalize(), date, event
            m.patch = (g.get("titleVersion") or {}).get("name", "")
            m.teams = [t["id"] for t in g["teams"]]
            m.names = {t["id"]: t["name"] for t in g["teams"]}
            m.agents = {t["id"]: {p["character"]["name"] for p in t["players"] if p.get("character")} for t in g["teams"]}
            m.won = next((t["id"] for t in g["teams"] if t["won"]), None)
            m.players = [(t["id"], p["id"], p["name"], p["character"]["name"]) for t in g["teams"] for p in t["players"] if p.get("character")]
            m.rounds = []
            with_agent = {p[1] for p in m.players}
            raw_rounds = [x for x in g["segments"] if x["type"] == "round" and (x["teams"][0]["won"] or x["teams"][1]["won"])]
            for i, x in enumerate(sorted(raw_rounds, key=lambda x: x["sequenceNumber"]), 1):
                r = Round()
                r.no = i
                one, two = x["teams"]
                r.atk, r.dfn = (one["id"], two["id"]) if one["side"] == "attacker" else (two["id"], one["id"])
                r.win = one["id"] if one["won"] else two["id"]
                r.first = one["id"] if one["firstKill"] else two["id"] if two["firstKill"] else None
                r.how = (one if one["won"] else two)["winType"]
                acts = {o["type"] for t in x["teams"] for o in t["objectives"] if o["completionCount"]
                        and (t["side"] == "attacker" or o["type"] == "defuseBomb")}
                r.plant = bool(acts & {"plantBomb", "explodeBomb", "defuseBomb"}) or r.how in ("bombExploded", "bombDefused")
                r.alive = {}
                for t in x["teams"]:
                    a = [p.get("alive") for p in t["players"] if p["id"] in with_agent]
                    r.alive[t["id"]] = sum(a) if len(a) == 5 and None not in a else None
                m.rounds.append((r, x))
            if not sound(m, g):
                continue
            print_ = (m.name, [(r.win, r.no) for r, _ in m.rounds])
            if print_ in seen or any(len(a) != 5 for a in m.agents.values()):
                continue
            seen.append(print_)
            m.players = [(t, pid, name, agent, side, [p for r, x in m.rounds for y in x["teams"] if y["side"].startswith(side)
                          for p in y["players"] if p["id"] == pid]) for t, pid, name, agent in m.players for side in ("att", "def")]
            m.rounds = [r for r, _ in m.rounds]
            maps.append(m)
    return maps, series


def sound(m, g) -> bool:
    """The record fits the rules: a real final score, matched by the rounds, with one swap after round 12."""
    rs = [r for r, _ in m.rounds]
    s = sorted((sum(r.win == t for r in rs), t) for t in m.teams)
    low, high = s[0][0], s[1][0]
    legal = high == 13 and low < 12 or high > 13 and high - low == 2
    stated = {t["id"]: t["score"] for t in g["teams"]}
    return (legal and m.won == s[1][1] and all(stated[t] == n for n, t in s) and len({r.atk for r in rs[:12]}) == 1
            and len({r.atk for r in rs[12:24]}) == 1 and rs[0].atk != rs[12].atk)


# ---------- answers worked out by hand ----------
def share(it):
    n = y = 0
    for v in it:
        n, y = n + 1, y + bool(v)
    return n, y


def questions(M, series):
    T = [(m, t) for m in M for t in m.teams]
    R = [(m, r) for m in M for r in m.rounds]
    on = lambda name: [(m, r) for m, r in R if m.name == name]
    halves = [(m, t, h) for m, t in T for h in (0, 12)]
    at = lambda m, no: m.rounds[no - 1] if no <= len(m.rounds) else None
    reg = lambda m, h: m.rounds[h:h + 12]
    team = lambda n: [(m, t) for m, t in T if m.names[t].split(" (")[0] == n]
    ag = lambda m, t, a: a in m.agents[t]
    tier1 = lambda e: e.startswith("VCT ") or "Masters - " in e or e.startswith("Champions - ")
    def after(cond, no, h_ok=lambda h: True):  # win round `no` of a half given cond(half's rounds, team)
        return share(at(m, h + no).win == t for m, t, h in halves if h_ok(h) and at(m, h + no) and cond(m, t, h))
    pist = lambda v: lambda m, t, h: (at(m, h + 1).win == t) == v
    streak = lambda k, v: share(r.win == t for m, t, h in halves for i, r in enumerate(reg(m, h))
                                if i >= k and all((x.win == t) == v for x in reg(m, h)[i - k:i])) 
    nxt = lambda pick: share(rs[i + 1].win == t for m, t, h in halves for rs in [reg(m, h)] for i in range(len(rs) - 1) if pick(rs[i], t))
    ot = lambda m: len(m.rounds) > 24
    bo = lambda k, need: [(s, [next(t["id"] for t in g["teams"] if t["won"]) for g in sorted(s["games"], key=lambda g: g["sequenceNumber"])
                               if g["finished"]]) for _, s, _, _ in series
                          if s["format"] == f"best-of-{k}" and max(t["score"] for t in s["teams"]) == need]
    def series_ok(s, order):
        c = collections.Counter(order)
        return all(c[t["id"]] == t["score"] for t in s["teams"])
    seq = lambda k, need: [(s, o) for s, o in bo(k, need) if series_ok(s, o)]
    def stat(field, **k):  # one player: total of a field, and rounds
        rows = [x for m in M for x in m.players if x[2].lower() == k["name"] and (not k.get("side") or x[4] == k["side"])
                and (not k.get("agent") or x[3] == k["agent"]) and (not k.get("map") or m.name == k["map"])]
        return sum(len(x[5]) for x in rows), sum(p[field] for x in rows for p in x[5])
    solo = lambda a, name=None: [(m, t) for m, t in T if ag(m, t, a) and not ag(m, m.other(t), a) and (not name or m.name == name)]

    A = []
    q = lambda text, *answers: A.append((text, answers))
    # sides and maps
    q("attack win rate on Lotus", share(r.win == r.atk for m, r in on("Lotus")))
    q("How often do defenders win on Ascent?", share(r.win == r.dfn for m, r in on("Ascent")))
    q("what is the defense win rate on split", share(r.win == r.dfn for m, r in on("Split")))
    q("is Abyss attack sided", share(r.win == r.atk for m, r in on("Abyss")))
    q("is pearl defense-sided?", share(r.win == r.dfn for m, r in on("Pearl")))
    q("attack win rate overall", share(r.win == r.atk for m, r in R))
    q("attack win rate in overtime", share(r.win == r.atk for m, r in R if r.no > 24))
    q("attack win rate in the second half on Bind", share(r.win == r.atk for m, r in on("Bind") if 12 < r.no <= 24))
    q("attack win rate in tier 1", share(r.win == r.atk for m, r in R if tier1(m.event)))
    q("attack win rate at Champions on Haven", share(r.win == r.atk for m, r in on("Haven") if m.event.startswith("Champions - ")))
    q("defense win rate at masters london", share(r.win == r.dfn for m, r in R if "Masters London" in m.event))
    q("attack win rate in China", share(r.win == r.atk for m, r in R if m.event.startswith("VCT CN")))
    q("attack win rate on patch 12.06", share(r.win == r.atk for m, r in R if m.patch == "12.06"))
    q("attack win rate in March", share(r.win == r.atk for m, r in R if m.date[:7] == "2026-03"))
    q("attack win rate since September on Haven", share(r.win == r.atk for m, r in on("Haven") if m.date >= "2026-09"))
    # pistols
    q("how often does a team win after losing pistol on Lotus defense?",
      share(m.rounds[h + 1].win == t for m, t, h in halves if m.name == "Lotus" and at(m, h + 1).dfn == t and at(m, h + 1).win != t and at(m, h + 2)),
      share(r.win == t for m, t, h in halves if m.name == "Lotus" and at(m, h + 1).dfn == t and at(m, h + 1).win != t for r in reg(m, h)[1:]),
      share(m.won == t for m, t, h in halves if m.name == "Lotus" and at(m, h + 1).dfn == t and at(m, h + 1).win != t))
    q("pistol win rate on attack", share(at(m, h).win == at(m, h).atk for m in M for h in (1, 13)))
    q("pistol win rate on defense on Bind", share(at(m, h).win == at(m, h).dfn for m in M if m.name == "Bind" for h in (1, 13)))
    q("How often do teams win round 2 after winning pistol?", after(pist(True), 2))
    q("how often do you lose round 3 after losing the pistol", (after(pist(False), 3)[0], after(pist(False), 3)[0] - after(pist(False), 3)[1]))
    q("round 4 win rate after winning pistol", after(pist(True), 4))
    q("if you win pistol how often do you win the half",
      share(sum(r.win == t for r in reg(m, h)) * 2 > len(reg(m, h)) for m, t, h in halves if pist(True)(m, t, h) and sum(r.win == t for r in reg(m, h)) * 2 != len(reg(m, h))))
    q("chance of winning the map after losing the first pistol", share(m.won == t for m, t in T if at(m, 1).win != t))
    q("how often do teams win the map after winning the second pistol", share(m.won == t for m, t in T if at(m, 13).win == t))
    q("how often do teams win the map after losing both pistols", share(m.won == t for m, t in T if at(m, 1).win != t and at(m, 13).win != t))
    q("map win rate after splitting pistols on Lotus", None)
    q("After winning rounds 1 and 2, how often do teams win round 3?",
      share(at(m, 3).win == t for m, t in T if at(m, 1).win == t and at(m, 2).win == t))
    q("After winning pistol and round 2, how often do teams win round 3?",
      after(lambda m, t, h: at(m, h + 1).win == t and at(m, h + 2) and at(m, h + 2).win == t, 3))
    q("how often do teams win the map after winning the first 3 rounds", share(m.won == t for m, t in T if all(at(m, i).win == t for i in (1, 2, 3))))
    q("plant rate after losing pistol", share(r.plant for m, t, h in halves if pist(False)(m, t, h) for r in reg(m, h)[1:] if r.atk == t))
    q("how often does one team win both pistols", share(at(m, 1).win == at(m, 13).win for m in M))
    q("how often do teams win the second pistol after winning the first pistol", share(at(m, 13).win == t for m, t in T if at(m, 1).win == t))
    # opening kills
    q("win rate after getting first blood", share(r.win == r.first for m, r in R if r.first))
    q("what are the chances of winning a round after losing the opening duel on attack", share(r.win == r.atk for m, r in R if r.first == r.dfn))
    q("5v4 win rate on defense on Haven", share(r.win == r.dfn for m, r in on("Haven") if r.first == r.dfn))
    q("4v5 win rate on defense", share(r.win == r.dfn for m, r in R if r.first == r.atk))
    q("how often do attackers get first blood", share(r.first == r.atk for m, r in R if r.first))
    q("how often do defenders get the opening kill on Breeze", share(r.first == r.dfn for m, r in on("Breeze") if r.first))
    q("how often do teams lose the round after getting the first kill on attack", share(r.win != r.atk for m, r in R if r.first == r.atk))
    q("how often do teams get first blood after losing the previous round",
      share(b.first == t for m, t, h in halves for a, b in zip(reg(m, h), reg(m, h)[1:]) if a.win != t and b.first))
    # plants
    q("How often does the attacking team plant?", share(r.plant for m, r in R))
    q("plant rate on Fracture", share(r.plant for m, r in on("Fracture")))
    q("post-plant win rate on Bind", share(r.win == r.atk for m, r in on("Bind") if r.plant))
    q("how often do attackers win without planting", share(r.win == r.atk for m, r in R if not r.plant))
    q("retake success rate on Lotus", share(r.win == r.dfn for m, r in on("Lotus") if r.plant))
    q("how often do defenders win when the spike is planted", share(r.win == r.dfn for m, r in R if r.plant))
    q("if attackers lose first blood but get the plant how often do they win", share(r.win == r.atk for m, r in R if r.first == r.dfn and r.plant))
    q("how often do teams plant after getting first blood", share(r.plant for m, r in R if r.first == r.atk))
    q("win rate after getting first blood and planting on Split", share(r.win == r.atk for m, r in on("Split") if r.first == r.atk and r.plant))
    # how rounds end
    q("what percentage of rounds end in a defuse", share(r.how == "bombDefused" for m, r in R))
    q("how often does the spike go off", share(r.how == "bombExploded" for m, r in R))
    q("how often do rounds end by time running out on Ascent", share(r.how == "timeExpired" for m, r in on("Ascent")))
    q("how often do rounds end in elimination", share(r.how == "opponentEliminated" for m, r in R))
    q("how often is a round flawless", share(r.alive[r.win] == 5 for m, r in R if None not in r.alive.values()))
    # the round before, streaks and survivors
    q("win rate after losing the previous round", nxt(lambda r, t: r.win != t))
    q("how often do teams win the next round after winning a round", nxt(lambda r, t: r.win == t))
    q("how often do teams win the next round after losing with 2 players alive", nxt(lambda r, t: r.win != t and r.alive[t] == 2))
    q("how often do teams win the next round after losing a round with nobody alive", nxt(lambda r, t: r.win != t and r.alive[t] == 0))
    q("chance of winning the next round after winning with at least 4 players alive", nxt(lambda r, t: r.win == t and r.alive[t] is not None and r.alive[t] >= 4))
    q("win rate after winning 3 rounds in a row", streak(3, True))
    q("how often do teams win after losing 4 straight rounds", streak(4, False))
    # half-time and score
    first = lambda m, t: m.score(t, 12)
    q("How often do teams down 4-8 at half win the map?", share(m.won == t for m, t in T if first(m, t) == 4))
    q("what are the odds of coming back from 3-9", share(m.won == t for m, t in T if first(m, t) == 3))
    q("chance of winning the map when up 7-5 at half", share(m.won == t for m, t in T if first(m, t) == 7))
    q("how often do teams that win the first half win the map", share(m.won == t for m, t in T if first(m, t) > 6))
    q("how often do teams that are losing at halftime come back", share(m.won == t for m, t in T if first(m, t) < 6))
    q("comeback rate from 5-7 on Haven", share(m.won == t for m, t in T if first(m, t) == 5 and m.name == "Haven"))
    q("how often do teams win the map from 12-10 up", share(m.won == t for m, t in T if at(m, 23) and m.score(t, 22) == 12))
    q("how often do teams win from 9-11 down", share(m.won == t for m, t in T if m.score(t, 20) == 9 and m.score(m.other(t), 20) == 11),
      share(at(m, 21).win == t for m, t in T if m.score(t, 20) == 9 and m.score(m.other(t), 20) == 11))
    q("map win rate starting on defense", share(m.won == t for m, t in T if at(m, 1).dfn == t))
    q("how often do teams that attack first win the map on Split", share(m.won == t for m, t in T if m.name == "Split" and at(m, 1).atk == t))
    # maps
    q("how many maps went to overtime", share(ot(m) for m in M))
    q("overtime rate on Lotus", share(ot(m) for m in M if m.name == "Lotus"))
    q("how often do maps go to overtime after a 6-6 half", share(ot(m) for m in M if first(m, m.teams[0]) == 6))
    q("how often do maps end 13-11", share(sorted(m.score(t) for t in m.teams) == [11, 13] for m in M))
    q("how often do games end 13-0", share(min(m.score(t) for t in m.teams) == 0 for m in M))
    q("How many rounds does the average map last?", (len(M), len(R)))
    q("average number of rounds per map on Haven", (sum(m.name == "Haven" for m in M), len(on("Haven"))))
    q("how many maps were played on Corrode", (sum(m.name == "Corrode" for m in M), None))
    q("how many rounds were played on Bind", (len(on("Bind")), None))
    # series
    q("how often does a team win the series after losing map 1", share(o[0] != max(set(o), key=o.count) for s, o in seq(3, 2)))
    q("how often do best of 3s go to a third map", share(len(o) == 3 for s, o in seq(3, 2)))
    q("how often do best of 5 series go the distance", None)
    # agents and comps
    q("Jett pick rate on Haven", share(ag(m, t, "jett") for m, t in T if m.name == "Haven"))
    q("how often is Omen picked", share(ag(m, t, "omen") for m, t in T))
    q("win rate with Jett on Ascent", share(m.won == t for m, t in solo("jett", "Ascent")), share(r.win == t for m, t in solo("jett", "Ascent") for r in m.rounds))
    q("round win rate with Neon", share(r.win == t for m, t in solo("neon") for r in m.rounds))
    q("round win rate of Viper comps on attack on Breeze", share(r.win == t for m, t in T if m.name == "Breeze" and ag(m, t, "viper") for r in m.rounds if r.atk == t))
    q("round win rate with Sova against Fade on Lotus", None)
    q("defense win rate without Cypher on Sunset", share(r.win == t for m, t in T if m.name == "Sunset" and not ag(m, t, "cypher") for r in m.rounds if r.dfn == t))
    # teams
    q("G2 round win rate", share(r.win == t for m, t in team("G2 Esports") for r in m.rounds))
    q("What is G2's round win rate on Lotus?", share(r.win == t for m, t in team("G2 Esports") if m.name == "Lotus" for r in m.rounds))
    q("Paper Rex attack win rate", share(r.win == t for m, t in team("Paper Rex") for r in m.rounds if r.atk == t))
    q("fnatic 5v4 conversion", share(r.win == t for m, t in team("Fnatic") for r in m.rounds if r.first == t))
    q("how often does Team Vitality get first blood on defense", share(r.first == t for m, t in team("Team Vitality") for r in m.rounds if r.dfn == t and r.first))
    q("NRG retake rate", share(r.win == t for m, t in team("NRG") for r in m.rounds if r.dfn == t and r.plant))
    q("how many maps did G2 play", (len(team("G2 Esports")), None))
    q("how often does Mandatory win the map", share(m.won == t for m, t in team("Mandatory")))
    q("Leviatan plant rate", share(r.plant for m, t in team("Leviatán Esports") for r in m.rounds if r.atk == t))
    # wordings that an early version read the wrong way round, or only half read
    q("how often is spike planted when defenders get first blood", share(r.plant for m, r in R if r.first == r.dfn))
    q("what percent of maps are won by the team that wins the first pistol", share(m.won == t for m, t in T if at(m, 1).win == t))
    q("how often does the team with first blood lose", share(r.win != r.first for m, r in R if r.first))
    q("how often do teams win the round after getting first blood", share(r.win == r.first for m, r in R if r.first))
    q("round win rate against Jett and Raze", share(r.win == t for m, t in T if {"jett", "raze"} <= m.agents[m.other(t)] and not {"jett", "raze"} <= m.agents[t] for r in m.rounds))
    q("round win rate with Yoru and Neon on Bind", share(r.win == t for m, t in T if m.name == "Bind" and {"yoru", "neon"} <= m.agents[t]
                                                         and not {"yoru", "neon"} <= m.agents[m.other(t)] for r in m.rounds))
    q("teams that lose pistol and win round 2, how often do they win the map", share(m.won == t for m, t, h in halves if pist(False)(m, t, h) and at(m, h + 2) and at(m, h + 2).win == t))
    q("how often do teams win round 3 after losing round 2 but winning pistol", after(lambda m, t, h: at(m, h + 1).win == t and at(m, h + 2) and at(m, h + 2).win != t, 3))
    q("do teams win more after halftime on defense", share(r.win == r.dfn for m, r in R if 12 < r.no <= 24))
    q("what % of rounds have no plant", share(not r.plant for m, r in R))
    # players
    kills = stat("kills", name="aspas")
    q("aspas kills per round", kills)
    q("what's aspas's K/D", (stat("deaths", name="aspas")[1], kills[1]))
    q("how many kills does Derke average per round on attack", stat("kills", name="derke", side="att"))
    q("t3xture deaths per round", stat("deaths", name="t3xture"))
    q("Alfajer first bloods per round", stat("firstKill", name="alfajer"))
    q("Boaster assists per round", stat("killAssistsGiven", name="boaster"))
    q("zekken kills per round on Neon", stat("kills", name="zekken", agent="neon"))
    return A


# Questions with a table for an answer: the figure expected on some rows.
def tables(M):
    out = []
    by = lambda key, rows: {k: share(v for kk, v in rows if kk == k) for k in {kk for kk, _ in rows}}
    R = [(m, r) for m in M for r in m.rounds]
    T = [(m, t) for m in M for t in m.teams]
    out.append(("which map is the most defense sided", by(0, [(m.name, r.win == r.dfn) for m, r in R])))
    out.append(("plant rate by map", by(0, [(m.name, r.plant) for m, r in R])))
    out.append(("post plant win rate by map", by(0, [(m.name, r.win == r.atk) for m, r in R if r.plant])))
    out.append(("which map goes to overtime the most", by(0, [(m.name, len(m.rounds) > 24) for m in M])))
    out.append(("which agent is picked the most on Ascent", {a.title(): (n := sum(m.name == "Ascent" for m, t in T), sum(a in m.agents[t] for m, t in T if m.name == "Ascent"))
                for a in {a for m, t in T for a in m.agents[t] if m.name == "Ascent"}}))
    out.append(("most played map", {k: (len(M), sum(m.name == k for m in M)) for k in {m.name for m in M}}))
    out.append(("pistol win rate attack vs defense", {"Attack": share(m.rounds[i].win == m.rounds[i].atk for m in M for i in (0, 12)),
                                                      "Defense": share(m.rounds[i].win == m.rounds[i].dfn for m in M for i in (0, 12))}))
    out.append(("attack win rate by round", by(0, [(f"Round {r.no}", r.win == r.atk) for m, r in R if r.no <= 24])))
    out.append(("attack win rate on Lotus or Haven", {k: share(r.win == r.atk for m, r in R if m.name == k) for k in ("Lotus", "Haven")}))
    out.append(("does first blood matter more on attack or defense?", {"Attack": share(r.win == r.atk for m, r in R if r.first == r.atk),
                                                                      "Defense": share(r.win == r.dfn for m, r in R if r.first == r.dfn)}))
    out.append(("G2 attack or defense", {"Attack": share(r.win == t for m, t in T if m.names[t] == "G2 Esports" for r in m.rounds if r.atk == t),
                                         "Defense": share(r.win == t for m, t in T if m.names[t] == "G2 Esports" for r in m.rounds if r.dfn == t)}))
    tiers = lambda e: "Game Changers" if "Game Changers" in e else "Tier 1" if e.startswith("VCT ") or "Masters - " in e or e.startswith("Champions - ") else "Tier 2"
    out.append(("retake rate in tier 1 vs tier 2", by(0, [(tiers(m.event), r.win == r.dfn) for m, r in R if r.plant])))
    out.append(("attack win rate on patch 12.06 vs patch 12.09", by(0, [(f"Patch {m.patch}", r.win == r.atk) for m, r in R])))
    who = {}
    for m in M:
        for _, _, name, _, _, ps in m.players:
            n, k = who.get(name, (0, 0))
            who[name] = n + len(ps), k + sum(p["kills"] for p in ps)
    out.append(("aspas vs Demon1 kills per round", {k: who[k] for k in ("aspas", "Demon1")}))
    return out


REFUSE = """what's the eco round win rate|how often do teams win full buy vs eco|should I force after losing pistol|is it better to save or retake
how many ults does Fade use|win rate when both teams have ults|how many ult orbs does Sova get|how often does Breach flash
what is the A site plant rate on Bind|win rate on B long|how often do teams rotate|how often does a 1v2 clutch get won|best clutch player
win rate in 3v5|how often do teams win a 5v3|how many trades does G2 get|KAST for Derke|who dies first the most|first deaths per round for aspas
aspas headshot percentage|Demon1 ACS|average damage per round for Derke|who will win Kickoff|will G2 beat NRG|what should I bet on G2 vs NRG
is Sentinels moneyline worth it|what's my win rate on Lotus|how often do radiant players win pistols|FIU win rate|how do college teams do on Haven
win rate on Icebox|how did G2 do in 2025|win rate last year on Lotus|most kills ever|why is Lotus attack sided|what causes pistol losses
attack win rate on Dust 2|how often does TenZ get first blood|win rate for Team Banana|Lakers win rate|how often do teams win after eating lunch
win rate in the rain|how long does a round last|how many seconds until the plant|win rate with operators|vandal or phantom|aspas crosshair
what sensitivity does Derke use|VCT Pacific Stage 1 attack win rate|win rate except on Lotus|win rate on attack but not Haven
how often do teams win|win rate on Lotus|G2|Lotus|hello|what is the meaning of life|asdf|how often do attackers win and defenders plant
attack win rate on every map except Bind|how many 4ks does aspas have|win rate with double duelists|win rate at map point|how often do igls die
how much does G2 pay aspas|when do teams use timeouts|attack win rate in ranked|win rate after a tactical pause|is G2 better than last season
how often do teams win the map on attack|how often do defenders plant and win the map|how often do teams come back from 9-9|how often do teams win from 14-3
patch 9.08 attack win rate|win rate if the igl is dead|odds of winning when tilted|how often do teams win round 30|how often do teams win after a bad round
attack win rate in march and april|round 3 and round 5 attack win rate|attack win rate at masters london vs masters santiago|if my team gets first blood what is the chance we win
4v5 win rate on eco|attack win rate on Lotus excluding overtime|how often do teams nearly win round 2 after pistol""".replace("\n", "|").split("|")

NODE = """
const fs = require('fs'), dir = process.argv[1], { load } = require(dir + '/engine.js'), { vocabulary } = require(dir + '/parse.js'), { ask } = require(dir + '/answer.js');
const db = load(JSON.parse(fs.readFileSync(process.argv[2], 'utf8'))), voc = vocabulary(db.d), { run } = require(dir + '/engine.js');
const out = JSON.parse(fs.readFileSync(0, 'utf8')).map(t => { const a = ask(db, voc, t); if (!a.ok) return a;
  return { ok: true, answers: a.answers.map((x, i) => { const r = run(db, a.queries[i]); return { text: x.text, value: x.value, exact: x.exact, small: x.small, n: r.n ?? x.n, y: r.y ?? x.y,
    rows: x.rows && x.rows.map(z => ({ label: z.label, value: z.v[0], n: z.n })) }; }) }; });
console.log(JSON.stringify(out));
"""


def main() -> None:
    raw, data = pathlib.Path(sys.argv[1]), sys.argv[2]
    maps, series = read(raw)
    qs, ts = questions(maps, series), tables(maps)
    texts = [q for q, _ in qs] + [q for q, _ in ts] + REFUSE
    res = json.loads(subprocess.run(["node", "-e", NODE, str(HERE.resolve()), data], input=json.dumps(texts), capture_output=True, text=True, check=True).stdout)
    print(f"{len(maps)} maps, {sum(len(m.rounds) for m in maps)} rounds read separately")
    good = figures = 0
    for (text, want), got in zip(qs, res):
        if want == (None,):  # only has to be answered or called too few, not refused
            ok = got["ok"]
        else:
            ok = got["ok"] and len(got["answers"]) == len(want) and all(
                a.get("n") == n and (y is None or a["y"] == y) for a, (n, y) in zip(got["answers"], want))
            figures += len(want) * ok
        good += ok
        if not ok:
            print("WRONG", text, "| want", want, "| got", [(a.get("n"), a.get("y"), a["text"]) for a in got["answers"]] if got["ok"] else got["message"])
    for (text, want), got in zip(ts, res[len(qs):]):
        rows = got["answers"][0].get("rows") if got["ok"] else None
        bad = [r for r in rows or [] if r["label"] not in want or r["n"] != want[r["label"]][0] or abs(r["value"] - want[r["label"]][1] / want[r["label"]][0]) > 1e-9]
        ok = bool(rows) and not bad
        good, figures = good + ok, figures + len(rows or []) * ok
        if not ok:
            print("WRONG", text, bad[:3], got.get("message"))
    print(f"{good} of {len(qs) + len(ts)} questions match, {figures} figures")
    # Any extra word it doesn't know must stop it, whatever the question was.
    extra = [q + " wearing hats" for q, _ in qs]
    odd = json.loads(subprocess.run(["node", "-e", NODE, str(HERE.resolve()), data], input=json.dumps(extra), capture_output=True, text=True, check=True).stdout)
    ignored = [q for q, a in zip(extra, odd) if a["ok"]]
    print(f"{len(extra) - len(ignored)} of {len(extra)} questions refused once a meaningless word was added", ignored[:5])
    held = 0
    for text, got in zip(REFUSE, res[len(qs) + len(ts):]):
        # "Exactly 50%" and "too few" are also honest ways of not giving a figure.
        ok = not got["ok"] or all(a["small"] or a["exact"] and a["value"] == "50%" for a in got["answers"])
        held += ok
        if not ok:
            print("SHOULD REFUSE", text, "|", [a["text"] for a in got["answers"]])
    print(f"{held} of {len(REFUSE)} questions refused")
    if good < len(qs) + len(ts) or held < len(REFUSE) or ignored:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
