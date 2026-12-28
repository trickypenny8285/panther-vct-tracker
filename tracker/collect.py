"""Collect finished VCT series: maps, agent comps and round results.

These fields are kept in GRID's final series state, so past series can be backfilled.
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import os
import re
import sqlite3
import sys

from . import queries
from .grid import VALORANT_TITLE_ID, GridClient, GridError

log = logging.getLogger("tracker.collect")

# Checked in order; the first match wins. Challengers circuits are named by country or
# sub-region (e.g. "Challengers DACH", "Challengers JPN"), so those map to their VCT region.
REGIONS = [
    (re.compile(r"americas|north america|\bna\b|brazil|\bbr\b|latam|latin america", re.I), "Americas"),
    (re.compile(r"emea|europe|\bdach\b|france|spain|\bmena\b|t[uü]rkiye|turkey|north//east|nordic"
                r"|italy|italia|portugal|poland|polska|\bcis\b|east surge|arabia", re.I), "EMEA"),
    (re.compile(r"pacific|japan|\bjpn\b|korea|\bkr\b|apac|\bsea\b|south east asia|southeast asia"
                r"|south asia|oceania|\boce\b", re.I), "Pacific"),
    (re.compile(r"china|\bcn\b", re.I), "China"),
    (re.compile(r"masters|champions(?! tour)", re.I), "International"),
]

# Series that are not real matches (GRID's test and sandbox feeds, showmatches). The live poller
# never watches them and the dashboard leaves them out. Override with TRACKER_EXCLUDE.
EXCLUDE = re.compile(os.environ.get("TRACKER_EXCLUDE", r"grid-test|\btest\b|sandbox|\bloop\b|showmatch"), re.I)


def excluded(tournament: str | None) -> bool:
    return bool(EXCLUDE.search(tournament or ""))


def region_of(tournament: str) -> str:
    for pattern, region in REGIONS:
        if pattern.search(tournament or ""):
            return region
    return "Other"


def iso(d: dt.datetime) -> str:
    return d.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def list_series(client: GridClient, start: dt.datetime, end: dt.datetime, attempts: int = 5) -> list[dict]:
    out, after = [], None
    while True:
        data = client.central(
            queries.LIST_SERIES,
            {"titleId": VALORANT_TITLE_ID, "from": iso(start), "to": iso(end), "after": after},
            attempts,
        )["allSeries"]
        out += [e["node"] for e in data["edges"]]
        if not data["pageInfo"]["hasNextPage"]:
            return out
        after = data["pageInfo"]["endCursor"]


def upsert_series_list(conn: sqlite3.Connection, nodes: list[dict]) -> None:
    for n in nodes:
        tournament = (n.get("tournament") or {}).get("name") or ""
        teams = [((t or {}).get("baseInfo") or {}).get("name") for t in n.get("teams") or []]
        conn.execute(
            """INSERT INTO series (id, start_time, tournament, region, teams) VALUES (?,?,?,?,?)
               ON CONFLICT(id) DO UPDATE SET start_time=excluded.start_time,
                 tournament=excluded.tournament, region=excluded.region, teams=excluded.teams""",
            (n["id"], n.get("startTimeScheduled"), tournament, region_of(tournament), json.dumps(teams)),
        )
    conn.commit()


def comp_of(agents: list[str | None]) -> str | None:
    """The five agents a team played, or None if they aren't known for sure. GRID sometimes lists
    a substitute or coach as well, without an agent."""
    played = [a for a in agents if a]
    return ",".join(sorted(played)) if len(played) == 5 and len(set(played)) == 5 else None


def store_summary(conn: sqlite3.Connection, series_id: str, state: dict) -> None:
    """Write maps, comps and rounds from a seriesState answer (finished or partial)."""
    for g in state.get("games") or []:
        if not g.get("map"):
            continue
        conn.execute(
            """INSERT INTO maps (game_id, series_id, seq, map, patch, finished) VALUES (?,?,?,?,?,?)
               ON CONFLICT(game_id) DO UPDATE SET map=excluded.map, patch=excluded.patch,
                 finished=excluded.finished, seq=excluded.seq""",
            (g["id"], series_id, g.get("sequenceNumber"), (g["map"]["name"] or "").title(),
             (g.get("titleVersion") or {}).get("name"), int(bool(g.get("finished")))),
        )
        for t in g.get("teams") or []:
            agents = []
            for p in t.get("players") or []:
                agent = ((p.get("character") or {}).get("name") or "").title() or None
                agents.append(agent)
                conn.execute(
                    "INSERT OR REPLACE INTO map_players VALUES (?,?,?,?,?)",
                    (g["id"], t["id"], p["id"], p.get("name"), agent),
                )
            comp = comp_of(agents)
            conn.execute(
                "INSERT OR REPLACE INTO map_teams VALUES (?,?,?,?,?,?)",
                (g["id"], t["id"], t.get("name"), int(bool(t.get("won"))), t.get("score"), comp),
            )
        for seg in g.get("segments") or []:
            if seg.get("type") != "round":
                continue
            teams = seg.get("teams") or []
            if not any(t.get("won") for t in teams):
                continue  # round not decided yet
            for t in teams:
                conn.execute(
                    "INSERT OR REPLACE INTO rounds VALUES (?,?,?,?,?,?)",
                    (g["id"], seg["sequenceNumber"], t["id"], (t.get("side") or "").lower() or None,
                     int(bool(t.get("won"))), t.get("winType")),
                )
    conn.commit()


# This many refusals in a row are not about single series: the key or the service has a problem.
REFUSED_IN_A_ROW = 5
# A server error can be about one series too, but each has been retried for over a minute by then. Two in
# a row mean the service is down, and waiting longer would delay the live capture.
SERVER_ERRORS_IN_A_ROW = 2


def summary_of(client: GridClient, series_id: str, refused: list[str]) -> dict | None:
    """The final state of one series, or None if GRID has none or refuses this one.

    Series are stored oldest first, so one that GRID answers with an error would otherwise keep
    every later one from being stored, run after run, until it is more than two weeks old.
    refused collects the ids refused since the last answer. Being told to slow down or a failing
    connection is not a refusal: waiting longer here would delay the live capture."""
    try:
        state = client.series_state(queries.SERIES_SUMMARY, series_id).get("seriesState")
    except GridError as e:
        server_error = "network error: HTTP 5" in str(e)
        if not server_error and ("rate" in str(e).lower() or "network error" in str(e)):
            raise
        refused.append(series_id)
        if len(refused) >= (SERVER_ERRORS_IN_A_ROW if server_error else REFUSED_IN_A_ROW):
            raise
        print(f"Series {series_id}: GRID refused it, skipped for now: {e}", file=sys.stderr)
        return None
    refused.clear()
    return state


def collect(client: GridClient, conn: sqlite3.Connection, days: int = 14, since: str | None = None) -> dict:
    """List series in the window, then fetch a summary for every finished series not stored yet."""
    now = dt.datetime.now(dt.timezone.utc)
    start = dt.datetime.fromisoformat(since.replace("Z", "+00:00")) if since else now - dt.timedelta(days=days)
    if start.tzinfo is None:
        start = start.replace(tzinfo=dt.timezone.utc)
    upsert_series_list(conn, list_series(client, start, now))
    refused: list[str] = []

    todo = conn.execute(
        "SELECT id FROM series WHERE finished = 0 AND start_time <= ? AND start_time >= ? ORDER BY start_time",
        (iso(now), iso(start)),
    ).fetchall()
    stored, unreadable = 0, []
    for (sid,) in todo:
        state = summary_of(client, sid, refused)
        if not state or not state.get("finished"):
            continue
        try:
            store_summary(conn, sid, state)
        except (KeyError, TypeError, AttributeError, sqlite3.IntegrityError) as e:
            # One series that GRID describes in an unexpected way must not block the ones after it.
            conn.rollback()
            log.warning("Series %s: can't read its summary: %r", sid, e)
            unreadable.append(sid)
            continue
        conn.execute("UPDATE series SET finished = 1, summary_at = ? WHERE id = ?", (iso(now), sid))
        conn.commit()
        stored += 1
    tournaments = [r[0] for r in conn.execute(
        "SELECT tournament || ' (' || COUNT(*) || ')' FROM series GROUP BY tournament ORDER BY MIN(start_time)")]
    return {"listed_window_start": iso(start), "checked": len(todo), "stored": stored, "unreadable": unreadable,
            "tournaments": tournaments}
