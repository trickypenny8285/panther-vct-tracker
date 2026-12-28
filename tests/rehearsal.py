"""Rehearse match days: made-up matches, a fake clock, GRID's rate limits and whatever goes wrong.

    day = Rehearsal(db_path, {"s1": ("VCT Pacific", 0, Series("s1", 60))})
    day.fault = lambda t, sid: "hang" if 600 < t < 700 else None
    day.play()
    day.report()    # what was stored, compared with what really happened
"""
from __future__ import annotations

import collections
import datetime as dt
import logging
import urllib.error
from unittest import mock

from tracker import db, grid, live, queries
from tracker.grid import GridClient

T0 = dt.datetime(2027, 1, 11, 8, 0, tzinfo=dt.timezone.utc)


class Killed(BaseException):
    """The machine went away: nothing in the program can catch this."""


class Clock:
    def __init__(self):
        self.t = 0.0
        self.kill_at = float("inf")

    def monotonic(self):
        return self.t

    def sleep(self, seconds):
        self.pass_time(max(seconds, 0.001))

    def pass_time(self, seconds):
        self.t += seconds
        if self.t >= self.kill_at:
            self.kill_at = float("inf")
            raise Killed

    def now(self):
        return T0 + dt.timedelta(seconds=self.t)


class Feed:
    """GRID as seen by the client. matches: id -> (tournament, scheduled second, Series or None if it never starts)."""

    def __init__(self, clock: Clock, matches: dict):
        self.clock, self.matches = clock, matches
        self.fault = lambda t, sid: None     # -> None, hang, reset, cut, 500, garbage, 429, empty, stale, odd
        self.others = lambda t: 0            # requests a minute made by someone else with the same key
        self.used: collections.Counter = collections.Counter()
        self.last: dict[str, dict] = {}
        self.timeout = lambda: live.TIMEOUT
        self.polls: dict[str, list[float]] = collections.defaultdict(list)

    def _limited(self, what: str, limit: int) -> bool:
        """GRID counts in fixed one-minute windows, not in the last 60 seconds."""
        key = (what, int(self.clock.t // 60))
        self.used[key] += 1
        return self.used[key] > limit

    def __call__(self, url, query, variables):
        sid = variables.get("id")
        t = self.clock.t
        fault = self.fault(t, sid)
        if fault == "hang":
            self.clock.pass_time(self.timeout())
            raise TimeoutError("timed out")
        self.clock.pass_time(0.35)
        if fault == "reset":
            raise urllib.error.URLError(ConnectionResetError(104, "Connection reset by peer"))
        if fault == "cut":
            raise ConnectionResetError(104, "Connection reset by peer")   # while reading the answer
        if fault == "500":
            return {"errors": [{"message": "network error: HTTP 502"}]}
        if fault == "garbage":
            raise ValueError("Expecting value: line 1 column 1 (char 0)")
        limited = (self._limited("central", 20) if sid is None
                   else self._limited(sid, 6) or self._limited("state", 180 - self.others(t)))
        if fault == "429" or limited:
            return {"errors": [{"message": "You have exceeded your rate limit, please try again later",
                                "path": ["seriesState"], "extensions": {
                                    "rateLimitPerMinute": 6, "rateLimitResetsIn": f"PT{60 - int(t % 60)}S",
                                    "errorType": "UNAVAILABLE", "errorDetail": "ENHANCE_YOUR_CALM"}}]}
        if sid is None:
            nodes = [{"id": s, "startTimeScheduled": live.iso(T0 + dt.timedelta(seconds=m[1])),
                      "tournament": {"name": m[0]}, "teams": []} for s, m in self.matches.items()]
            nodes = [n for n in nodes if variables["from"] <= n["startTimeScheduled"] <= variables["to"]]
            return {"data": {"allSeries": {"pageInfo": {"hasNextPage": False}, "edges": [{"node": n} for n in nodes]}}}
        if fault == "empty" or self.matches[sid][2] is None:
            return {"data": {"seriesState": None}}
        if query == queries.SERIES_LIVE:
            self.polls[sid].append(t)
        if fault == "stale" and sid in self.last:
            return {"data": {"seriesState": self.last[sid]}}
        state = self.matches[sid][2].state(self.clock.t)
        if state and fault != "stale":
            self.last[sid] = state
        if fault == "odd" and state and state["games"]:
            state = {**state, "games": state["games"][:-1] + [{**state["games"][-1], "teams": [{"id": None, "players": [{}]}] * 2}]}
        return {"data": {"seriesState": state}}


class Rehearsal:
    HANDOFF_SECONDS = 75

    def __init__(self, path, matches: dict):
        self.clock, self.path = Clock(), path
        self.feed = Feed(self.clock, matches)
        self.runs: list[dict | str] = []
        for module in (live, grid):
            module.log = logging.getLogger("rehearsal")
        logging.getLogger("rehearsal").setLevel("CRITICAL")

    def one_run(self, **kw) -> dict | str:
        """One GitHub job: open the database, watch, end. Returns run()'s answer or how it broke."""
        conn = db.connect(self.path)
        conn.execute("PRAGMA synchronous = OFF")  # only the made-up machine can lose power here
        client = GridClient(transport=self.feed, timeout=live.TIMEOUT)
        self.feed.timeout = lambda: client.timeout
        try:
            with mock.patch.object(live, "time", self.clock), mock.patch.object(grid, "time", self.clock), \
                    mock.patch.object(live, "_now", self.clock.now):
                out = live.watch(client, conn, **{"soft_minutes": 270, **kw})
        except Killed:
            out = "killed"
        except Exception as e:
            out = f"crashed: {type(e).__name__}: {e}"
        finally:
            conn.close()
        self.runs.append(out)
        return out

    def play(self, cron_seconds: float = 3300, until: float = 24 * 3600, **kw) -> None:
        """Runs one after the other like in GitHub: a handoff starts the next one after about a minute;
        otherwise the schedule does, up to an hour later."""
        while self.clock.t < until:
            out = self.one_run(**kw)
            if isinstance(out, dict) and out["handoff"]:
                self.clock.t += self.HANDOFF_SECONDS
            elif all(m[2] is None or self.clock.t > m[2].end for m in self.feed.matches.values()):
                return
            else:
                self.clock.t += cron_seconds

    def report(self) -> dict:
        conn = db.connect(self.path)
        buys = {(r["game_id"], r["round_no"], r["team_id"]): r["loadout_value"]
                for r in conn.execute("SELECT * FROM round_economy")}
        stored = [dict(r) for r in conn.execute("SELECT * FROM ult_uses ORDER BY captured_at")]
        truth = {k: v for m in self.feed.matches.values() if m[2] for k, v in m[2].buys.items()}
        ults = [u for m in self.feed.matches.values() if m[2] for u in m[2].ults]
        rounds = {tuple(r) for r in conn.execute("SELECT game_id, round_no FROM rounds")}
        played = {(g, n) for g, n, _ in truth}
        conn.close()
        false, placed, wrong, unsure = 0, 0, 0, 0
        left = sorted(ults, key=lambda u: u.at)
        for s in stored:
            seen = (dt.datetime.fromisoformat(s["captured_at"].replace("Z", "+00:00")) - T0).total_seconds()
            match = next((u for u in reversed(left) if (u.game, u.player) == (s["game_id"], s["player_id"])
                          and u.at <= seen + 1), None)
            if match is None:
                false += 1
                continue
            left.remove(match)
            if s["round_uncertain"]:
                unsure += 1
            elif s["round_no"] == match.round_no:
                placed += 1
            else:
                wrong += 1
        return {"buys": sum(k in buys for k in truth), "buys_all": len(truth),
                "buys_right": sum(buys.get(k) == v for k, v in truth.items()),
                "buys_extra": len(set(buys) - set(truth)),
                "ults": len(ults) - len(left), "ults_all": len(ults), "false": false, "placed": placed,
                "wrong_round": wrong, "unsure": unsure, "missed": left,
                "rounds": len(rounds & played), "rounds_all": len(played), "runs": len(self.runs)}
