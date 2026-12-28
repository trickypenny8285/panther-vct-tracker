"""A made-up VCT series that looks like GRID's live feed, together with what really happened in it.

The shape follows GRID's own test match (series 6), watched for two hours on 2026-12-28:
  * a round stays "started, not finished" until the next one starts, also in the seconds after it was won;
  * the clock counts down 30 (or 45) seconds of buying, then up to 100 of play, and stands at 0 in a timeout;
  * a player's loadout drops to 0 when they die and starts the next round at what they kept;
  * between maps and before the first one, no map is in play.

Series.state(t) is GRID's answer at t seconds. Series.ults and Series.buys are the truth to compare with.
"""
from __future__ import annotations

import bisect
import copy
import dataclasses
import datetime as dt
import random

AGENTS = {"jett": 8, "sova": 8, "omen": 7, "killjoy": 9, "breach": 9, "neon": 8, "raze": 8, "viper": 9, "skye": 8, "phoenix": 6}
MAPS = ["ascent", "bind", "haven", "lotus", "icebox"]
AFTER_ROUND = 7
EPOCH = dt.datetime(2027, 1, 11, 7, 55, tzinfo=dt.timezone.utc)  # second 0; GRID runs 5 minutes behind


@dataclasses.dataclass(frozen=True)
class Ult:
    game: str
    round_no: int
    player: str
    at: float
    points: int


class Series:
    """maps: list of final scores, for example [(13, 9), (14, 16)]. Everything else follows from the seed."""

    def __init__(self, sid: str, start: float, maps=((13, 9), (11, 13), (14, 12)), seed: int = 1,
                 between_maps: float = 600, timeouts: bool = True):
        self.sid, self.start, self.rng = sid, start, random.Random(f"{sid}/{seed}")
        self.timeouts = timeouts
        self.ults: list[Ult] = []
        self.buys: dict[tuple[str, int, str], int] = {}   # highest loadout before the first death
        self.round_times: dict[tuple[str, int], tuple[float, float]] = {}  # start, start of the next
        self.map_times: list[tuple[float, float]] = []
        self._at: list[float] = []
        self._changes: list = []   # changes to the state, in order of _at
        self._now = {"id": sid, "started": True, "finished": False, "games": []}
        self._done = 0
        t = start
        for n, score in enumerate(maps, 1):
            t = self._map(n, score, t) + between_maps
        self.end = t - between_maps
        self._change(self.end, lambda s: s.update(finished=True))

    # Building the timeline

    def _change(self, t: float, fn) -> None:
        i = bisect.bisect_right(self._at, t)
        self._at.insert(i, t)
        self._changes.insert(i, fn)

    def _winners(self, score: tuple[int, int]) -> list[int]:
        """Who wins each round (0 or 1), in an order the rules allow."""
        rng, (a, b) = self.rng, score
        if max(a, b) == 13:
            order = [0] * a + [1] * b
            last = 0 if a > b else 1
            order.remove(last)
            rng.shuffle(order)
            return order + [last]
        order = [0] * 12 + [1] * 12
        rng.shuffle(order)
        for _ in range((a + b - 24) // 2 - 1):
            order += rng.choice(([0, 1], [1, 0]))
        return order + [0 if a > b else 1] * 2

    def _map(self, n: int, score: tuple[int, int], t: float) -> float:
        rng, gid = self.rng, f"{self.sid}-g{n}"
        teams = [f"{self.sid}-A", f"{self.sid}-B"]
        players = {team: [f"{team}{k}" for k in range(5)] for team in teams}
        everyone = players[teams[0]] + players[teams[1]]
        agent = {p: a for team in teams for p, a in zip(players[team], rng.sample(sorted(AGENTS), 5))}
        points = dict.fromkeys(everyone, 0)
        idx = len(self._games_built())
        self._index = idx + 1

        def team_of(p):
            return 0 if p in players[teams[0]] else 1

        def on_player(p, **values):
            def fn(s):
                g = s["games"][idx]
                g["teams"][team_of(p)]["players"][everyone.index(p) % 5].update(values)
                for team in g["teams"]:
                    team["loadoutValue"] = sum(q["loadoutValue"] for q in team["players"])
            return fn

        def begin(s):
            s["games"].append({
                "id": gid, "sequenceNumber": n, "started": True, "finished": False,
                "map": {"name": MAPS[(n - 1) % len(MAPS)]}, "titleVersion": {"name": "12.00"}, "_clock": (0, 0),
                "teams": [{"id": team, "name": team, "side": None, "won": False, "score": 0, "money": 0, "loadoutValue": 0,
                           "players": [{"id": p, "name": p, "character": {"name": agent[p]}, "alive": True, "money": 800,
                                        "loadoutValue": 0, "ultimatePoints": 0} for p in players[team]]} for team in teams],
                "segments": []})

        self.map_times.append((t, 0.0))
        self._change(t, begin)
        winners = self._winners(score)
        kept = dict.fromkeys(everyone, 0)
        for rnd, winner in enumerate(winners, 1):
            overtime = rnd > 24
            attacker = 0 if rnd <= 12 or (overtime and rnd % 2) else 1
            if rnd in (1, 13) or overtime:
                kept = dict.fromkeys(everyone, 0)
            if rnd == 13:
                points = dict.fromkeys(everyone, 0)
            if overtime:
                points = {p: AGENTS[agent[p]] - 3 for p in everyone}
            began = t
            buying = 45 if rnd in (1, 13) else 30
            pause = 60 if self.timeouts and rng.random() < 0.08 else 0

            def start(s, rnd=rnd, attacker=attacker, kept=dict(kept), points=dict(points), t=t, buying=buying):
                g = s["games"][idx]
                if g["segments"]:
                    g["segments"][-1]["finished"] = True
                g["segments"].append({"sequenceNumber": rnd, "type": "round", "started": True, "finished": False, "teams": [
                    {"id": team, "side": "attacker" if i == attacker else "defender", "won": False, "winType": ""}
                    for i, team in enumerate(teams)]})
                g["_clock"] = (t, buying)
                for i, team in enumerate(g["teams"]):
                    team["side"] = "attacker" if i == attacker else "defender"
                    for p in team["players"]:
                        p.update(alive=True, loadoutValue=kept[p["id"]], ultimatePoints=points[p["id"]])
                    team["loadoutValue"] = sum(p["loadoutValue"] for p in team["players"])
            self._change(t, start)

            loadout = dict(kept)
            for i, team in enumerate(teams):
                per_player = rng.choice([500, 700]) if rnd in (1, 13) else 4600 if overtime else rng.choice([300, 1600, 3000, 4500])
                for p in players[team]:
                    loadout[p] = max(kept[p], per_player + rng.randrange(0, 300, 50))
                    self._change(t + rng.uniform(4, buying - 3), on_player(p, loadoutValue=loadout[p]))
                self.buys[(gid, rnd, team)] = sum(loadout[p] for p in players[team])
            t += buying + pause
            self._change(t, lambda s, t=t: s["games"][idx].update(_clock=(t, 100)))

            length = rng.uniform(25, 95)
            alive = [list(players[teams[0]]), list(players[teams[1]])]
            losers = rng.randint(3, 5) if rng.random() < 0.2 else 5
            deaths = [1 - winner] * losers + [winner] * rng.randint(0, 4)
            rng.shuffle(deaths)
            moments = sorted(rng.uniform(8, length) for _ in deaths)
            fallen = []
            for side, at in zip(deaths, moments):
                p = alive[side].pop(rng.randrange(len(alive[side])))
                fallen.append((p, t + at))
                self._change(t + at, on_player(p, alive=False, loadoutValue=0))
            died = dict(fallen)

            events = [(at, p, 1) for p, at in fallen]                       # a point for dying
            events += [(at, rng.choice(alive[1 - team_of(p)] or [p]), 1) for p, at in fallen]  # and for a kill
            for p in everyone:
                if points[p] >= AGENTS[agent[p]] and rng.random() < 0.6:
                    events.append((t + rng.uniform(1, min(died.get(p, t + length) - t, length)), p, "ult"))
            events.sort(key=lambda e: e[0])
            for at, p, what in events:
                if what == "ult":
                    self.ults.append(Ult(gid, rnd, p, at, points[p]))
                    points[p] = 0
                else:
                    points[p] = min(points[p] + 1, AGENTS[agent[p]])
                self._change(at, on_player(p, ultimatePoints=points[p]))
            t += length

            def won(s, winner=winner):
                g = s["games"][idx]
                g["teams"][winner]["score"] += 1
                g["segments"][-1]["teams"][winner].update(won=True, winType="opponentEliminated")
            self._change(t, won)
            kept = {p: 0 if p in died else loadout[p] for p in everyone}
            for p in players[teams[0]] + players[teams[1]]:                 # one more point for the round
                if rng.random() < 0.3:
                    points[p] = min(points[p] + 1, AGENTS[agent[p]])
                    self._change(t + 0.01, on_player(p, ultimatePoints=points[p]))
            if rnd < len(winners):
                t += AFTER_ROUND
            self.round_times[(gid, rnd)] = (began, t)

        def finish(s):
            g = s["games"][idx]
            g["finished"] = g["segments"][-1]["finished"] = True
            g["teams"][winners[-1]]["won"] = True
        self._change(t, finish)
        self.map_times[-1] = (self.map_times[-1][0], t)
        return t

    def _games_built(self):
        return range(getattr(self, "_index", 0))

    # Answering

    def state(self, t: float) -> dict | None:
        """What GRID shows at t. Call it with t going up only."""
        if t < self.start:
            return None
        while self._done < len(self._at) and self._at[self._done] <= t:
            self._changes[self._done](self._now)
            self._done += 1
        out = copy.deepcopy(self._now)
        out["updatedAt"] = (EPOCH + dt.timedelta(seconds=t)).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
        for g in out["games"]:
            began, length = g.pop("_clock")
            g["clock"] = {"currentSeconds": max(0, round(length - (t - began))), "ticking": not g["finished"],
                          "ticksBackwards": True, "type": "gameClock"}
        return out
