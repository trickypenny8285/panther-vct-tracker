"""Live capture for the stats that GRID Open Access does not keep per round.

GRID keeps economy (loadoutValue, money) and ultimatePoints only on the current map snapshot,
so this polls each live series about every 10 seconds (Open Access allows 6 calls per series
per minute) and records:

  * round economy: the highest team loadout value seen while all ten players were alive,
    which is the closest snapshot to "what each team bought";
  * ult usage: a player's ultimatePoints dropping between two polls means they used their ult,
    except when the game itself lowers everyone's points (see points_reset).

The data is delayed 5 minutes by GRID; that does not matter for these stats.
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import sqlite3
import time

from . import queries
from .collect import excluded, iso, list_series, store_summary, upsert_series_list
from .grid import GridClient

log = logging.getLogger("tracker.live")

# Open Access allows 6 calls per series per minute. Spacing them evenly matters: sending them
# back to back uses the whole minute's allowance in seconds and leaves the rest of it unwatched.
POLL_SECONDS = 10.1
# A series can start late or early: keep checking from this long before its scheduled start...
EARLY = dt.timedelta(minutes=45)
# ...and keep a run waiting for it until this long after.
LATE = dt.timedelta(hours=3)
# A series scheduled longer ago than this is no longer watched, even if GRID never marks it
# finished. This is also what stops runs from handing off forever.
LOOKBACK = dt.timedelta(hours=12)
# Longest wait for one answer. While it lasts, no other series is polled.
TIMEOUT = 8
# A series whose answers take longer than this is asked less often, so it can't hold up the others.
SLOW_SECONDS = 4
# With nothing live or due, give up after this long without one successful answer from GRID. During
# a match the poller keeps trying instead: giving up would lose the rest of the match as well.
MAX_OUTAGE_SECONDS = 900
# The final summary of a series is tried this often here. After that it is left to the next collect.
SUMMARY_TRIES = 5
# GRID can answer with a slightly older snapshot than the one before. One that is much older
# means that the feed itself started over (the test feed does).
STALE = dt.timedelta(minutes=2)
# A cast takes an ult from full (6 or more points) to zero. A drop of 3 or less is not a cast: every
# overtime round starts with all players set to 3 points short of full, which lowers anyone above that.
MIN_ULT_DROP = 4
CHEAPEST_ULT = 6
# Points someone can plausibly earn between using an ult and the next poll. A drop to more than this
# is the game being set back to an earlier moment (a replayed round).
MAX_POINTS_AFTER_ULT = 3
FIRST_ROUND_OF_SECOND_HALF = 13
# Every round opens with a buy phase of at least 30 seconds, in which nobody can ult. If the last
# poll was this recent and saw the previous round, the new round is still in its buy phase.
BUY_PHASE_SECONDS = 25
# After a longer gap the round clock can still show it: buy phases count down from 30 or 45, and the
# playing time only gets down to 45 at least 85 seconds (30 of buying, 55 of play) into a round.
BUY_CLOCK_MAX = 45
BUY_CLOCK_MAX_GAP = 80
# If the poller breaks this many times without ever running for long, it won't get better by itself.
MAX_CRASHES = 8
CRASH_FREE_SECONDS = 600


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _time(text: str | None) -> dt.datetime | None:
    try:
        when = dt.datetime.fromisoformat((text or "").replace("Z", "+00:00"))
    except ValueError:
        return None
    return when if when.tzinfo else when.replace(tzinfo=dt.timezone.utc)


def _rounds(game: dict) -> list[dict]:
    return [s for s in game.get("segments") or []
            if s.get("type") == "round" and s.get("started") and s.get("sequenceNumber") is not None]


def current_round(game: dict) -> int | None:
    return max((s["sequenceNumber"] for s in _rounds(game) if not s.get("finished")), default=None)


def last_round(game: dict) -> int | None:
    return max((s["sequenceNumber"] for s in _rounds(game)), default=None)


def lineup(team: dict) -> list[dict]:
    """The team's players in the map. GRID sometimes also lists a substitute or coach, without an agent."""
    players = team.get("players") or []
    return [p for p in players if (p.get("character") or {}).get("name")] or players


def points_reset(rnd: int | None, prev_round: int | None, points: list[int | None]) -> bool:
    """True if ultimate points went down because the second half began, not because of ults.

    The game sets everyone to zero at half-time. Seen from one poll to the next that looks like
    up to ten ults at once. An ult cast in the last seconds of round 12 can't be told apart from
    the reset, so it is not counted either. The same goes for a round that is played again: the
    game goes back to the points everyone had before it.
    """
    if points and all(p == 0 for p in points):
        return True
    if rnd is None:
        return False
    if prev_round is None:
        return rnd == FIRST_ROUND_OF_SECOND_HALF
    if rnd < prev_round:
        return True
    return prev_round < FIRST_ROUND_OF_SECOND_HALF <= rnd


def used_ult(before: int, after: int, same_round: bool) -> bool:
    """True if this drop in ultimate points is a cast. Within one round nothing else takes points
    away, so there a cheap ult (6 points) also counts if its user earned 3 again before the poll."""
    if after > MAX_POINTS_AFTER_ULT:
        return False
    return before - after >= MIN_ULT_DROP or (same_round and before >= CHEAPEST_ULT and after < before)


def still_buying(all_alive: bool, gap_seconds: float, clock_seconds: int | None) -> bool:
    """True if a round that started after the last poll is certainly still in its buy phase."""
    if not all_alive:
        return False
    if gap_seconds <= BUY_PHASE_SECONDS:
        return True
    return clock_seconds is not None and 0 < clock_seconds <= BUY_CLOCK_MAX and gap_seconds <= BUY_CLOCK_MAX_GAP


def place_ult(rnd: int | None, prev_round: int | None, buying: bool) -> tuple[int | None, bool, str | None]:
    """Decide which round an ult belongs to when its points dropped between two polls.

    rnd is the live round at this poll, prev_round the live round at the previous poll, and
    buying says whether rnd is certainly still in its buy phase (see still_buying).
    Returns (round_no, uncertain, reason); reason is None when both polls saw the same round.

    Polls are about 10 seconds apart, so a round can end and the next begin between them.
    Nobody ults in the buy phase, so an ult first seen there was cast at the end of the previous
    round. After a longer gap in the polling, it could have been cast in either round.
    """
    if rnd is not None and rnd == prev_round:
        return rnd, False, None
    if rnd is None:
        return prev_round, True, "no_live_round"
    if prev_round is None:
        return rnd, True, "no_previous_round"
    if rnd - prev_round != 1:
        return rnd, True, "rounds_skipped"
    if buying:
        return prev_round, False, "round_change_buy_phase"
    return rnd, True, "round_change_in_play"


class SeriesTracker:
    """Keeps the previous snapshot of one series so changes between polls can be detected.

    The snapshot is also stored in live_state, so when one run hands off to the next, the new
    run compares its first poll with the old run's last one.
    """

    def __init__(self, conn: sqlite3.Connection, series_id: str):
        self.conn, self.series_id = conn, series_id
        self.in_play = False  # a map was being played at the last poll
        self._load()
        # GRID's own time of the newest snapshot
        self.newest: dt.datetime | None = max(self.last_seen.values(), default=None)

    def _load(self) -> None:
        self.ult_points: dict[tuple[str, str], int] = {}  # (game_id, player_id) -> points
        self.last_round: dict[str, int | None] = {}
        self.last_seen: dict[str, dt.datetime] = {}  # GRID's time when each map was last polled
        for r in self.conn.execute("SELECT game_id, last_round, ult_points, updated_at FROM live_state"
                                   " WHERE series_id = ?", (self.series_id,)):
            self.last_round[r["game_id"]] = r["last_round"]
            self.last_seen[r["game_id"]] = _time(r["updated_at"])
            for player, pts in json.loads(r["ult_points"]).items():
                self.ult_points[(r["game_id"], player)] = pts

    def forget(self) -> None:
        """Drop the stored snapshot once the series is no longer watched."""
        self.conn.execute("DELETE FROM live_state WHERE series_id = ?", (self.series_id,))
        self.conn.commit()

    def observe(self, state: dict, captured_at: dt.datetime | None = None) -> dict:
        captured_at = captured_at or _now()
        # How long ago the last poll was is a question about the match, so GRID's clock decides:
        # if its feed stands still for a minute, our polls 10 seconds apart have a gap of a minute.
        seen_at = _time(state.get("updatedAt")) or captured_at
        found = {"economy": 0, "ults": 0, "stale": 0, "errors": 0}
        if self.newest and self.newest - STALE < seen_at < self.newest:
            found["stale"] = 1
            return found
        self.newest = seen_at
        self.in_play = False
        for g in state.get("games") or []:
            if not g.get("started") or not g.get("map"):
                continue
            if g.get("finished") and g["id"] not in self.last_seen:
                continue  # over, and either seen to its end already or never watched
            self.in_play = self.in_play or not g.get("finished")
            try:
                self._observe_map(g, captured_at, seen_at, found)
                self.conn.commit()
            except Exception:  # an answer in an unexpected shape costs this poll, never the match
                log.exception("Series %s: can't read this snapshot", self.series_id)
                found["errors"] += 1
                self.conn.rollback()
                self._load()
        return found

    def _observe_map(self, g: dict, captured_at: dt.datetime, seen_at: dt.datetime, found: dict) -> None:
        self._ensure_map(g)
        prev_round = self.last_round.get(g["id"])
        # After the last round nothing is live, but ults since the last poll were still used in it.
        rnd = last_round(g) if g.get("finished") else current_round(g)
        teams = [t for t in g.get("teams") or [] if t.get("id")]
        alive = {t["id"]: sum(1 for p in lineup(t) if p.get("alive")) for t in teams}
        all_alive = len(teams) == 2 and all(n == 5 for n in alive.values())

        if rnd is not None and all_alive and not g.get("finished"):
            for t in teams:
                if t.get("loadoutValue") is None:
                    continue
                self.conn.execute(
                    """INSERT INTO round_economy VALUES (?,?,?,?,?,1)
                       ON CONFLICT(game_id, round_no, team_id) DO UPDATE SET
                         money = CASE WHEN excluded.loadout_value > loadout_value
                                      THEN excluded.money ELSE money END,
                         loadout_value = MAX(loadout_value, excluded.loadout_value),
                         samples = samples + 1""",
                    (g["id"], rnd, t["id"], t["loadoutValue"], t.get("money")),
                )
                found["economy"] += 1

        clock = g.get("clock") or {}
        seen = self.last_seen.get(g["id"])
        gap = (seen_at - seen).total_seconds() if seen and seen <= seen_at else float("inf")
        self.last_seen[g["id"]] = seen_at
        buying = still_buying(all_alive, gap, clock.get("currentSeconds"))
        reset = points_reset(rnd, prev_round, [p.get("ultimatePoints") for t in teams for p in lineup(t)])
        if rnd != prev_round:
            # Points of someone missing from this answer can't be compared later: by then the game may
            # have reset them in a round change that this poll already used up.
            here = {(g["id"], p.get("id")) for t in teams for p in t.get("players") or []
                    if p.get("ultimatePoints") is not None}
            for key in [k for k in self.ult_points if k[0] == g["id"] and k not in here]:
                del self.ult_points[key]
        for t in teams:
            enemy = next((o for o in teams if o["id"] != t["id"]), None)
            for p in t.get("players") or []:
                pts = p.get("ultimatePoints")
                if pts is None or not p.get("id"):
                    continue
                key = (g["id"], p["id"])
                before = self.ult_points.get(key)
                self.ult_points[key] = pts
                if before is None or reset or not used_ult(before, pts, rnd is not None and rnd == prev_round):
                    continue
                round_no, uncertain, reason = place_ult(rnd, prev_round, buying)
                self.conn.execute(
                    """INSERT OR IGNORE INTO ult_uses (game_id, round_no, round_uncertain, prev_round,
                         round_reason, team_id, player_id, player_name, agent, points_before, clock_seconds,
                         clock_ticks_backwards, clock_type, team_alive, enemy_alive, team_loadout, captured_at)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (g["id"], round_no, int(uncertain), prev_round, reason, t["id"], p["id"],
                     p.get("name"), ((p.get("character") or {}).get("name") or "").title() or None,
                     before, clock.get("currentSeconds"), int(bool(clock.get("ticksBackwards"))), clock.get("type"),
                     alive.get(t["id"]), alive.get(enemy["id"]) if enemy else None,
                     t.get("loadoutValue"), iso(captured_at)),
                )
                found["ults"] += 1
        if g.get("finished"):
            self.conn.execute("DELETE FROM live_state WHERE game_id = ?", (g["id"],))
            del self.last_seen[g["id"]]
            return
        self.last_round[g["id"]] = rnd
        points = {player: pts for (gid, player), pts in self.ult_points.items() if gid == g["id"]}
        self.conn.execute("INSERT OR REPLACE INTO live_state VALUES (?,?,?,?,?)",
                          (g["id"], self.series_id, rnd, json.dumps(points), iso(seen_at)))

    def _ensure_map(self, g: dict) -> None:
        self.conn.execute(
            "INSERT OR IGNORE INTO maps (game_id, series_id, seq, map, finished) VALUES (?,?,?,?,0)",
            (g["id"], self.series_id, g.get("sequenceNumber"), (g["map"]["name"] or "").title()),
        )


def refresh_schedule(client: GridClient, conn: sqlite3.Connection, ahead: dt.timedelta) -> None:
    now = _now()
    upsert_series_list(conn, list_series(client, now - LOOKBACK, now + ahead, attempts=1))


def scheduled(conn: sqlite3.Connection, start: dt.datetime, end: dt.datetime) -> list[str]:
    """Unfinished real matches (no test feeds) scheduled between start and end."""
    rows = conn.execute(
        "SELECT id, tournament FROM series WHERE finished = 0 AND start_time > ? AND start_time <= ? "
        "ORDER BY start_time", (iso(start), iso(end))).fetchall()
    return [r["id"] for r in rows if not excluded(r["tournament"])]


def store_finished(client: GridClient, conn: sqlite3.Connection, series_id: str) -> None:
    summary = client.series_state(queries.SERIES_SUMMARY, series_id, attempts=1).get("seriesState")
    if summary:
        store_summary(conn, series_id, summary)
        conn.execute("UPDATE series SET finished = 1, summary_at = ? WHERE id = ?", (iso(_now()), series_id))
        conn.commit()


class SlowSeries:
    """Which series to leave alone for a while. One request at a time is made, so a series whose
    answers hang would otherwise take the polls of all the others with it."""

    def __init__(self):
        self.times: dict[str, int] = {}
        self.until: dict[str, float] = {}

    def record(self, sid: str, started: float) -> None:
        if time.monotonic() - started < SLOW_SECONDS:
            self.times.pop(sid, None)
            return
        self.times[sid] = self.times.get(sid, 0) + 1
        self.until[sid] = time.monotonic() + POLL_SECONDS * min(2 ** self.times[sid], 6)

    def skip(self, sid: str) -> bool:
        return time.monotonic() < self.until.get(sid, 0.0)


def new_totals() -> dict:
    return {"polls": 0, "economy": 0, "ults": 0, "empty": 0, "stale": 0, "errors": 0, "series": set(),
            "outage_minutes": 0, "crashes": 0, "handoff": False}


def run(client: GridClient, conn: sqlite3.Connection, budget_minutes: float = 325,
        soft_minutes: float | None = None, series_ids: list[str] | None = None,
        wait_minutes: float = 180, rediscover_every: float = 300, start_check_every: float = 30,
        totals: dict | None = None) -> dict:
    """Poll live series, and wait for ones scheduled in the next wait_minutes.

    Ends when nothing is live or due, or when the time budget runs out. In the second case
    "handoff" is true: another run should start right away. After soft_minutes the run ends at
    the first moment no map is being played, so the handoff falls between maps when it can.

    series_ids pins the poller to given ids (for example the sandbox loop feed) and skips discovery.
    totals goes on counting from an earlier part of the same run (see watch).
    """
    started = time.monotonic()
    deadline = started + budget_minutes * 60
    soft_deadline = started + (budget_minutes if soft_minutes is None else soft_minutes) * 60
    ahead = dt.timedelta(minutes=wait_minutes)
    pinned = series_ids is not None
    trackers: dict[str, SeriesTracker] = {sid: SeriesTracker(conn, sid) for sid in series_ids or []}
    next_poll: dict[str, float] = {}
    # Series that finished, and how often fetching the final summary failed. It is fetched at the
    # next poll slot, so it never waits on the rate limit while other series need polling.
    ended: dict[str, int] = {}
    totals = new_totals() if totals is None else totals
    status: dict[str, str] = {}  # last logged status of each series
    slow = SlowSeries()
    next_refresh = next_check = 0.0
    last_ok = started
    listed = False  # GRID's schedule was read at least once
    waiting_logged = False

    def answered() -> None:
        nonlocal last_ok
        last_ok = time.monotonic()

    def failed(what: str, error: Exception) -> None:
        conn.rollback()
        totals["errors"] += 1
        outage = time.monotonic() - last_ok
        totals["outage_minutes"] = max(totals["outage_minutes"], round(outage / 60, 1))
        log.warning("%s failed: %s: %s", what, type(error).__name__, error)
        if outage > MAX_OUTAGE_SECONDS and not trackers and not due():
            raise error

    def log_status(sid: str, now: str) -> None:
        if status.get(sid) != now:
            status[sid] = now
            log.info("Series %s: %s", sid, now)

    def observe(sid: str, state: dict) -> None:
        found = trackers[sid].observe(state)
        totals["polls"] += 1
        for what in ("economy", "ults", "stale", "errors"):
            totals[what] += found[what]
        totals["series"].add(sid)
        log_status(sid, "map in play" if trackers[sid].in_play else "no map in play")
        if found["economy"] or found["ults"]:
            log.info("Series %s: %d economy samples, %d ults", sid, found["economy"], found["ults"])

    def due() -> list[str]:
        now = _now()
        return [s for s in scheduled(conn, now - LATE, now + ahead) if s not in trackers and s not in ended]

    def check_start(sid: str) -> None:
        """Start watching a series if it is being played. One that already ended is stored instead."""
        asked = time.monotonic()
        try:
            state = client.series_state(queries.SERIES_LIVE, sid, attempts=1).get("seriesState")
            answered()
            if not state or not state.get("started"):
                return
            if state.get("finished"):
                store_finished(client, conn, sid)
                return
            log.info("Live: series %s", sid)
            trackers[sid] = SeriesTracker(conn, sid)
            next_poll[sid] = time.monotonic() + POLL_SECONDS
            observe(sid, state)
        except Exception as e:  # one series failing must not hide the others
            failed(f"Series {sid}: start check", e)
        finally:
            slow.record(sid, asked)

    def poll(sid: str) -> None:
        asked = time.monotonic()
        try:
            if sid in ended:
                ended[sid] += 1
                store_finished(client, conn, sid)
                answered()
                log.info("Series %s: finished", sid)
                trackers.pop(sid).forget()
                return
            state = client.series_state(queries.SERIES_LIVE, sid, attempts=1).get("seriesState")
            answered()
            if not state:
                totals["empty"] += 1
                log_status(sid, "GRID has no data right now")
                return
            observe(sid, state)
            if pinned:
                # Sandbox / pinned mode: keep round results current from the live snapshot.
                store_summary(conn, sid, state)
            elif state.get("finished"):
                ended[sid] = 0
        except Exception as e:
            failed(f"Series {sid}: poll", e)
            if ended.get(sid, 0) >= SUMMARY_TRIES:
                log.warning("Series %s: no final summary; the next collect will try again", sid)
                trackers.pop(sid).forget()
        finally:
            slow.record(sid, asked)

    def poll_due_series() -> None:
        for sid in list(trackers):
            if time.monotonic() < next_poll.get(sid, 0.0) or (len(trackers) > 1 and slow.skip(sid)):
                continue
            next_poll[sid] = time.monotonic() + POLL_SECONDS
            poll(sid)

    while True:
        now = time.monotonic()
        if now >= deadline or (now >= soft_deadline and not any(t.in_play for t in trackers.values())):
            totals["handoff"] = not pinned and bool(trackers or due())
            break

        if not pinned and now >= next_check:
            next_check = now + start_check_every
            utc = _now()
            since = utc - LATE
            if now >= next_refresh:
                try:
                    refresh_schedule(client, conn, ahead)
                    answered()
                    listed = True
                except Exception as e:
                    failed("Listing series", e)
                    next_refresh = now + 2 * start_check_every
                else:
                    next_refresh = now + rediscover_every
                    since = utc - LOOKBACK
                    current = set(scheduled(conn, since, utc + ahead))
                    for sid in [s for s in trackers if s not in current]:
                        log.info("Series %s: no longer watched", sid)
                        trackers.pop(sid).forget()
            for sid in scheduled(conn, since, utc + EARLY):
                if sid in trackers or sid in ended or slow.skip(sid):
                    continue
                check_start(sid)
                poll_due_series()  # many checks in a row must not delay the polls

        if not trackers:
            if pinned or (listed and not due()):
                break
            if not waiting_logged:
                log.info("No live series yet, one is scheduled soon; waiting.")
                waiting_logged = True
            time.sleep(max(0.0, min(next_check, deadline) - time.monotonic()))
            continue
        waiting_logged = False

        poll_due_series()

        wake = [deadline] if pinned else [deadline, next_check]
        for sid in trackers:
            pause = slow.until.get(sid, 0.0) if len(trackers) > 1 else 0.0
            wake.append(max(next_poll.get(sid, 0.0), pause))
        time.sleep(max(0.0, min(wake) - time.monotonic()))
    return {**totals, "series": sorted(totals["series"])}


def watch(client: GridClient, conn: sqlite3.Connection, budget_minutes: float = 325,
          soft_minutes: float | None = None, **options) -> dict:
    """run(), started again if it breaks. What it knew is in the database, so little is lost."""
    began = time.monotonic()
    totals = new_totals()
    in_a_row = 0
    while True:
        started = time.monotonic()
        used = (started - began) / 60
        try:
            return run(client, conn, max(0.0, budget_minutes - used),
                       None if soft_minutes is None else max(0.0, soft_minutes - used), totals=totals, **options)
        except Exception:
            conn.rollback()
            totals["crashes"] += 1
            in_a_row = 1 if time.monotonic() - started > CRASH_FREE_SECONDS else in_a_row + 1
            log.exception("The poller broke (%d)", totals["crashes"])
            if in_a_row >= MAX_CRASHES:
                raise
            time.sleep(min(5 * 2 ** (in_a_row - 1), 60))
