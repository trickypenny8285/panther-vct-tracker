"""Whole match days against a made-up GRID, with the failures a real one can have.

What was stored is compared with what really happened in the made-up matches (see rehearsal.py).
"""
import http.server
import pathlib
import socket
import sqlite3
import tempfile
import threading
import time
import unittest
from unittest import mock

from tests.match_sim import Series
from tests.rehearsal import Rehearsal
from tracker import grid, live
from tracker.grid import GridClient, GridError

MINUTE = 60


def between(start, end, fault, sid=...):
    """A fault from one minute to another, for one series, for the schedule (None) or for everything."""
    return lambda t, s: fault if start * MINUTE < t < end * MINUTE and (sid is ... or s == sid) else None


class RehearsalTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = pathlib.Path(tmp.name) / "t.db"

    def day(self, *matches, fault=None):
        """matches: (id, scheduled minute, real start minute[, final scores])."""
        day = Rehearsal(self.path, {
            m[0]: ("VCT Pacific - Kickoff", m[1] * MINUTE, Series(m[0], m[2] * MINUTE, *m[3:], seed=n))
            for n, m in enumerate(matches)})
        if fault:
            day.feed.fault = fault
        self.rehearsal = day
        return day

    def play(self, *matches, **kw):
        day = self.day(*matches, fault=kw.pop("fault", None))
        day.play(**kw)
        return day.report()

    def assertComplete(self, res, buys=0, ults=0, unsure=0):
        """Nothing false, nothing in the wrong round, and at most this many missed."""
        self.assertEqual((res["false"], res["wrong_round"], res["buys_extra"]), (0, 0, 0))
        self.assertGreaterEqual(res["buys"], res["buys_all"] - buys)
        self.assertGreaterEqual(res["ults"], res["ults_all"] - ults)
        self.assertLessEqual(res["unsure"], unsure)

    def test_a_full_match_with_overtime(self):
        res = self.play(("s1", 0, 15, [(13, 9), (11, 13), (16, 14)]))
        self.assertComplete(res)
        self.assertEqual(res["buys_right"], res["buys_all"])
        self.assertEqual(res["rounds"], res["rounds_all"])
        self.assertGreater(res["ults_all"], 60)

    def test_four_matches_at_once_across_a_handoff(self):
        res = self.play(("p1", 0, 5), ("c1", 30, 35), ("e1", 60, 62), ("a1", 120, 170))
        self.assertGreater(res["runs"], 1)
        self.assertComplete(res)
        self.assertEqual(res["rounds"], res["rounds_all"])

    def test_handoff_in_the_middle_of_maps(self):
        res = self.play(("s1", 0, 5), budget_minutes=40)
        self.assertGreater(res["runs"], 3)
        self.assertComplete(res, buys=6, ults=2, unsure=4)

    def test_match_that_starts_before_its_time(self):
        self.assertComplete(self.play(("s1", 60, 20)))

    def test_schedule_requests_hang_or_are_refused(self):
        for fault in ("hang", "429", "500"):
            with self.subTest(fault):
                self.path.unlink(missing_ok=True)
                self.assertComplete(self.play(("s1", 0, 10), fault=between(20, 200, fault, None)))

    def test_one_series_that_hangs_does_not_cost_the_others(self):
        res = self.play(("bad", 0, 5), ("s1", 0, 5), ("s2", 0, 5), fault=between(0, 500, "hang", "bad"), until=6 * 3600)
        stored = {u.game.split("-")[0] for u in res["missed"]}
        self.assertLessEqual(stored, {"bad"})
        for sid in ("s1", "s2"):
            polls = self.rehearsal.feed.polls[sid][5:]
            self.assertLess(max(b - a for a, b in zip(polls, polls[1:])), 45)

    def test_dropped_connections_and_broken_answers(self):
        for fault in ("reset", "cut", "garbage", "500", "429", "empty", "stale", "odd"):
            with self.subTest(fault):
                self.path.unlink(missing_ok=True)
                count = iter(range(10 ** 6))
                res = self.play(("s1", 0, 5), fault=lambda t, s: fault if next(count) % 10 == 9 else None)
                self.assertComplete(res, ults=1, unsure=1)
                self.assertEqual(res["runs"], 1)

    def test_long_outage_during_a_match(self):
        for fault in ("500", "hang"):
            with self.subTest(fault):
                self.path.unlink(missing_ok=True)
                res = self.play(("s1", 0, 5), fault=between(50, 80, fault))
                self.assertEqual(res["runs"], 1)
                self.assertGreater(self.rehearsal.runs[0]["outage_minutes"], 28)
                self.assertComplete(res, buys=30, ults=len(res["missed"]), unsure=5)
                for u in res["missed"]:  # nothing before or after the outage
                    self.assertTrue(49.8 * MINUTE < u.at < 80.5 * MINUTE, u)
                polls = self.rehearsal.feed.polls["s1"]
                self.assertLess(next(t for t in polls if t > 80 * MINUTE), 81 * MINUTE)

    def test_outage_during_the_wait_for_a_match(self):
        self.assertComplete(self.play(("s1", 120, 122), fault=between(5, 60, "500")))

    def test_machine_dies(self):
        day = self.day(("s1", 0, 5))
        day.clock.kill_at = 45 * MINUTE
        day.play(cron_seconds=60)
        self.assertEqual(day.runs[0], "killed")
        self.assertComplete(day.report(), buys=4, ults=2, unsure=3)

    def test_program_errors_are_survived(self):
        real, calls = live.scheduled, iter(range(10 ** 6))

        def broken(*args):
            if next(calls) % 60 == 59:
                raise sqlite3.OperationalError("database is locked")
            return real(*args)

        with mock.patch.object(live, "scheduled", broken):
            res = self.play(("s1", 0, 5))
        self.assertGreater(self.rehearsal.runs[0]["crashes"], 1)
        self.assertGreater(self.rehearsal.runs[0]["polls"], 500)  # counted across the restarts
        self.assertComplete(res)

    def test_error_that_never_goes_away_ends_the_run(self):
        day = self.day(("s1", 0, 5))
        with mock.patch.object(live, "scheduled", side_effect=sqlite3.DatabaseError("malformed")):
            self.assertIn("malformed", day.one_run())
        self.assertLess(day.clock.t, 10 * MINUTE)

    def test_match_moved_to_another_day_while_it_is_played(self):
        day = self.day(("s1", 0, 5))
        real = day.feed.__class__.__call__

        def moved(feed, *args):
            if feed.clock.t > 40 * MINUTE:
                feed.matches["s1"] = ("VCT Pacific - Kickoff", 20 * 3600, feed.matches["s1"][2])
            return real(feed, *args)

        with mock.patch.object(day.feed.__class__, "__call__", moved):
            day.one_run()
        self.assertComplete(day.report())

    def test_final_summary_that_never_comes(self):
        res = self.play(("p1", 0, 5, [(13, 2)]), ("s1", 0, 5), until=3 * 3600,
                        fault=lambda t, s: "500" if s == "p1" and t > self.end_of("p1") + 15 else None)
        self.assertEqual({u.game for u in res["missed"]}, set())
        self.assertComplete(res)
        self.assertFalse(self.rehearsal.runs[0]["handoff"])

    def end_of(self, sid):
        return self.rehearsal.feed.matches[sid][2].end

    def test_someone_else_uses_most_of_the_rate_limit(self):
        day = self.day(("s1", 0, 5), ("s2", 0, 5))
        day.feed.others = lambda t: 165
        day.play()
        self.assertComplete(day.report())


class Answer(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        what = self.server.plan.pop(0) if self.server.plan else "ok"
        if what == "hang":
            time.sleep(1)
            return
        if what == "reset":
            self.connection.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, b"\1\0\0\0\0\0\0\0")
            self.connection.close()
            return
        body = b"<html>Bad gateway</html>" if what == "html" else b'{"data": {"ok": true}}'
        self.send_response(what if isinstance(what, int) else 200)
        self.send_header("Content-Length", str(len(body) + (50 if what == "cut" else 0)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class NetworkTests(unittest.TestCase):
    """The client on real connections: every failure is a GridError, or is tried again if asked to."""

    def setUp(self):
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Answer)
        self.server.handle_error = lambda *args: None
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        url = f"http://127.0.0.1:{self.server.server_address[1]}/"
        for name, value in (("SERIES_STATE_URL", url), ("CENTRAL_URL", url)):
            p = mock.patch.object(grid, name, value)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.dict("os.environ", {"no_proxy": "127.0.0.1", "NO_PROXY": "127.0.0.1"})
        p.start()
        self.addCleanup(p.stop)
        self.client = GridClient(api_key="none", timeout=0.3)

    def test_every_failure(self):
        for what in ("hang", "reset", "cut", "html", 429, 502, 403):
            with self.subTest(what):
                self.server.plan = [what]
                started = time.monotonic()
                with self.assertRaises(GridError):
                    self.client.series_state("q", str(what), attempts=1)
                self.assertLess(time.monotonic() - started, 0.9)
                self.assertEqual(self.client.series_state("q", str(what), attempts=1), {"ok": True})

    def test_collect_tries_again(self):
        self.server.plan = ["hang", "reset", 502, 429]
        with mock.patch.object(grid.time, "sleep"):
            self.assertEqual(self.client.central("q"), {"ok": True})


if __name__ == "__main__":
    unittest.main()
