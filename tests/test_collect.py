"""Storing finished series when GRID refuses some of them."""
import contextlib
import datetime as dt
import io
import json
import pathlib
import tempfile
import unittest
from unittest import mock

from tracker import analyze, collect, db
from tracker.grid import GridClient, GridError

REFUSAL = {"errors": [{"message": "Requester forbidden to make query", "path": ["seriesState"],
                       "extensions": {"errorType": "PERMISSION_DENIED"}}], "data": {}}  # GRID's own words


def series_state(sid, agent="KAY/O"):
    """A finished best-of-one that A wins 13-0."""
    teams = [{"id": t, "name": t, "won": t == "A", "score": 13 if t == "A" else 0,
              "players": [{"id": f"{t}{k}", "name": f"{t}{k}", "character": {"name": a}}
                          for k, a in enumerate([agent, "sova", "omen", "jett", "viper"])]} for t in "AB"]
    rounds = [{"sequenceNumber": n, "type": "round", "teams": [
        {"id": "A", "side": "attacker" if n <= 12 else "defender", "won": True, "winType": "opponentEliminated"},
        {"id": "B", "side": "defender" if n <= 12 else "attacker", "won": False}]} for n in range(1, 14)]
    return {"id": sid, "started": True, "finished": True, "games": [
        {"id": f"g{sid}", "sequenceNumber": 1, "finished": True, "map": {"name": "ascent"},
         "titleVersion": {"name": "12.00"}, "teams": teams, "segments": rounds}]}


class FakeGrid:
    def __init__(self, ids, refused=()):
        start = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=3)
        self.nodes = [{"id": sid, "startTimeScheduled": collect.iso(start + dt.timedelta(hours=i)),
                       "tournament": {"name": "VCT Americas - Kickoff 2027"}, "teams": []} for i, sid in enumerate(ids)]
        self.refused, self.asked = set(refused), []

    def __call__(self, url, query, variables):
        if "allSeries" in query:
            return {"data": {"allSeries": {"edges": [{"node": n} for n in self.nodes],
                                           "pageInfo": {"hasNextPage": False, "endCursor": None}}}}
        self.asked.append(variables["id"])
        return REFUSAL if variables["id"] in self.refused else {"data": {"seriesState": series_state(variables["id"])}}


class CollectTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.conn = db.connect(pathlib.Path(self.tmp.name) / "t.db")

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def collect(self, grid):
        with contextlib.redirect_stderr(io.StringIO()) as said:
            result = collect.collect(GridClient(transport=grid), self.conn)
        return result, said.getvalue()

    def stored(self):
        return [r[0] for r in self.conn.execute("SELECT id FROM series WHERE finished = 1 ORDER BY start_time")]

    def test_one_refused_series_does_not_block_the_later_ones(self):
        grid = FakeGrid(["1", "2", "3", "4"], refused=["2"])
        result, said = self.collect(grid)
        self.assertEqual(self.stored(), ["1", "3", "4"])
        self.assertEqual(result["stored"], 3)
        self.assertIn("Series 2: GRID refused it", said)
        # It is asked again at the next run, and stored once GRID has it.
        grid.refused.clear()
        self.collect(grid)
        self.assertEqual(self.stored(), ["1", "2", "3", "4"])

    def test_everything_refused_still_fails_visibly(self):
        grid = FakeGrid([str(i) for i in range(1, 9)], refused=[str(i) for i in range(1, 9)])
        with self.assertRaises(GridError):
            self.collect(grid)
        self.assertEqual(len(grid.asked), collect.REFUSED_IN_A_ROW)

    def test_scattered_refusals_are_not_counted_together(self):
        ids = [str(i) for i in range(1, 13)]
        result, _ = self.collect(FakeGrid(ids, refused=ids[::2]))
        self.assertEqual(result["stored"], 6)

    def test_a_server_error_for_one_series_does_not_block_the_later_ones(self):
        grid = FakeGrid(["1", "2", "3", "4"], refused=["2"])
        broken = {"errors": [{"message": "network error: HTTP 500"}]}   # what the client makes of a 5xx answer
        with mock.patch(f"{__name__}.REFUSAL", broken), mock.patch("time.sleep"):
            self.collect(grid)
            self.assertEqual(self.stored(), ["1", "3", "4"])
            # If the service itself is down, stop soon: the live capture is waiting.
            down = FakeGrid(["1", "2", "3", "4", "5", "6"], refused=["2", "5", "6"])
            with self.assertRaises(GridError):
                self.collect(down)
        self.assertEqual(sorted(set(down.asked)), ["2", "5"])

    def test_agent_names_are_shown_the_way_the_game_writes_them(self):
        self.collect(FakeGrid(["1"]))
        out = pathlib.Path(self.tmp.name) / "data.json"
        analyze.build(self.conn, out)
        comps = {a for row in json.loads(out.read_text())["comps"] for a in row["comp"]}
        self.assertEqual(comps, {"KAY/O", "Sova", "Omen", "Jett", "Viper"})


if __name__ == "__main__":
    unittest.main()
