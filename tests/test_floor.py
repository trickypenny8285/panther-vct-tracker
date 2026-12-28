"""A database that lost data must not be published or become the newest saved copy."""
import contextlib
import io
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

from tracker import analyze, db
from tracker.__main__ import main

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPT = ROOT / ".github" / "scripts" / "check-database.sh"
NOW = {"series": 1957, "maps": 4797, "maps_left_out": 37, "ult_records": 60, "economy_records": 400}


def fill(conn, series=20, ults=6, buys=8):
    """Finished series with one map each, plus rows captured live."""
    for i in range(series):
        conn.execute("INSERT INTO series (id, tournament, finished) VALUES (?, 'VCT Americas', 1)", (f"s{i}",))
        conn.execute("INSERT INTO maps (game_id, series_id, seq, map, finished) VALUES (?,?,1,'Ascent',1)",
                     (f"g{i}", f"s{i}"))
    for i in range(ults):
        conn.execute("INSERT INTO ult_uses (game_id, round_no, team_id, player_id, points_before) VALUES ('g0',?,'A','p',7)",
                     (i,))
    for i in range(buys):
        conn.execute("INSERT INTO round_economy VALUES ('g0', ?, 'A', 20000, 0, 1)", (i,))
    conn.commit()


class FloorTests(unittest.TestCase):
    def test_same_or_more_passes(self):
        self.assertEqual(analyze.below_floor(NOW, NOW, live=True), ([], False))
        more = {k: v + 5 for k, v in NOW.items()}
        self.assertEqual(analyze.below_floor(more, NOW, live=True), ([], False))

    def test_an_empty_database_is_caught(self):
        empty = dict.fromkeys(NOW, 0)
        self.assertEqual(analyze.below_floor(empty, NOW),
                         (["0 finished series, it had 1957", "0 finished maps, it had 4834"], True))
        self.assertEqual(len(analyze.below_floor(empty, NOW, live=True)[0]), 4)

    def test_the_last_two_weeks_only_is_caught(self):
        # What a run collects into a new database: the series of the last 14 days.
        recent = {**NOW, "series": 31, "maps": 70, "maps_left_out": 1}
        self.assertTrue(analyze.below_floor(recent, NOW)[1])

    def test_a_rule_that_leaves_out_more_maps_is_not_a_loss(self):
        stricter = {**NOW, "maps": 4000, "maps_left_out": 834}
        self.assertEqual(analyze.below_floor(stricter, NOW, live=True), ([], False))

    def test_a_small_drop_in_series_is_allowed(self):
        self.assertEqual(analyze.below_floor({**NOW, "series": 1900}, NOW), ([], False))
        self.assertTrue(analyze.below_floor({**NOW, "series": 1700}, NOW)[1])

    def test_one_missing_live_record_is_reported_against_the_live_site(self):
        one_less = {**NOW, "ult_records": 59}
        self.assertEqual(analyze.below_floor(one_less, NOW, live=True), (["59 ults captured live, it had 60"], False))
        self.assertEqual(analyze.below_floor(one_less, NOW), ([], False))  # the monthly snapshot can be old

    def test_an_older_copy_of_the_database_is_not_another_database(self):
        # All the series, fewer live records: what a restored backup looks like. Carry on with it.
        missing, replaced = analyze.below_floor({**NOW, "economy_records": 100}, NOW, live=True)
        self.assertEqual((missing, replaced), (["100 buys captured live, it had 400"], False))

    def test_snapshot_from_before_live_records_were_counted(self):
        old = {"series": 1957, "maps": 4834, "rounds_with_economy": 34, "ults": 59, "ults_unplaced": 1}
        self.assertEqual(analyze.below_floor({**NOW, "ult_records": 0, "economy_records": 0}, old, live=True),
                         ([], False))

    def test_nothing_to_compare_with(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = pathlib.Path(tmp)
            self.assertEqual(analyze.read_floor(tmp / "none.json"), {})
            (tmp / "bad.json").write_text("<html>not found</html>")
            self.assertEqual(analyze.read_floor(tmp / "bad.json"), {})
            (tmp / "sample.json").write_text(json.dumps({"sample": True, "counts": NOW}))
            self.assertEqual(analyze.read_floor(tmp / "sample.json"), {})
            (tmp / "list.json").write_text("[1]")
            self.assertEqual(analyze.read_floor(tmp / "list.json"), {})

    def test_counts_include_every_live_record(self):
        with tempfile.TemporaryDirectory() as tmp:
            conn = db.connect(pathlib.Path(tmp) / "t.db")
            fill(conn)
            # A test feed's records are not shown on the site, but they are still stored.
            conn.execute("INSERT INTO series (id, tournament, finished) VALUES ('t', 'GRID-TEST', 0)")
            conn.execute("INSERT INTO maps (game_id, series_id, seq, map, finished) VALUES ('tg','t',1,'Ascent',0)")
            conn.execute("INSERT INTO ult_uses (game_id, round_no, team_id, player_id, points_before) VALUES ('tg',1,'A','p',7)")
            counts = analyze.build(conn, pathlib.Path(tmp) / "data.json")
            conn.close()
            self.assertEqual((counts["series"], counts["maps_left_out"], counts["ult_records"], counts["economy_records"]),
                             (20, 20, 7, 8))
            self.assertEqual(json.loads((pathlib.Path(tmp) / "data.json").read_text())["counts"], counts)


class CheckDatabaseTests(unittest.TestCase):
    """The script the workflow runs right after it restores the database."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = pathlib.Path(self.tmp.name)
        full = db.connect(self.dir / "full.db")
        fill(full)
        (self.dir / "backup").mkdir()
        analyze.build(full, self.dir / "backup" / "stats.json")   # the monthly snapshot
        analyze.build(full, self.dir / "site.json")               # what the site shows
        full.close()

    def tearDown(self):
        self.tmp.cleanup()

    def database(self, **what):
        path = self.dir / "restored.db"
        conn = db.connect(path)
        fill(conn, **what)
        conn.close()
        return path

    def check(self, database, accept="false", site="site.json"):
        env_file = self.dir / "github-env"
        env_file.write_text("")
        bin_dir = self.dir / "bin"   # the workflow calls "python"
        bin_dir.mkdir(exist_ok=True)
        if not (bin_dir / "python").exists():
            (bin_dir / "python").symlink_to(sys.executable)
        env = {"PATH": f"{bin_dir}:{os.environ['PATH']}", "PYTHONPATH": str(ROOT), "GITHUB_ENV": str(env_file),
               "ACCEPT": accept, "SITE_DATA_URL": (self.dir / site).as_uri(), "GITHUB_REPOSITORY": "x/y"}
        res = subprocess.run([str(SCRIPT), str(database)], cwd=self.dir, env=env, capture_output=True, text=True,
                             timeout=60)
        self.assertEqual(res.returncode, 0, res.stderr)
        return env_file.read_text().split(), res.stdout

    def test_the_same_database_passes(self):
        shutil.copy(self.dir / "full.db", self.dir / "same.db")
        self.assertEqual(self.check(self.dir / "same.db")[0], [])

    def test_an_empty_database_is_set_aside(self):
        set_, out = self.check(self.dir / "nothing-restored.db")
        self.assertEqual(set_, ["DB_SMALLER=lost"])
        self.assertIn("Missing: 0 finished series, it had 20 in the live site", out)
        self.assertIn("::error::", out)

    def test_a_damaged_file_is_set_aside(self):
        """Live capture has to be able to start on what is left, or the match is lost as well."""
        path = self.dir / "damaged.db"
        content = (self.dir / "full.db").read_bytes()
        for damaged in (b"not a database" * 500, content[:len(content) // 2]):
            for accept, expected in (("false", "DB_SMALLER=lost"), ("true", "DB_ACCEPTED=true")):
                path.unlink(missing_ok=True)
                path.write_bytes(damaged)
                self.assertEqual(self.check(path, accept=accept)[0], [expected])
                conn = db.connect(path)
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM series").fetchone()[0], 0)
                conn.close()

    def test_one_missing_live_record_fails_the_run_but_carries_on(self):
        set_, out = self.check(self.database(ults=5))
        self.assertEqual(set_, ["DB_SMALLER=some"])
        self.assertIn("Missing: 5 ults captured live, it had 6 in the live site", out)

    def test_a_loss_can_be_accepted(self):
        set_, out = self.check(self.database(series=2, ults=0, buys=0), accept="true")
        self.assertEqual(set_, ["DB_ACCEPTED=true"])
        self.assertIn("::warning::", out)

    def test_accepting_changes_nothing_when_nothing_is_missing(self):
        shutil.copy(self.dir / "full.db", self.dir / "same.db")
        self.assertEqual(self.check(self.dir / "same.db", accept="true")[0], [])

    def test_site_unreachable_falls_back_to_the_monthly_snapshot(self):
        set_, out = self.check(self.dir / "nothing-restored.db", site="gone.json")
        self.assertEqual(set_, ["DB_SMALLER=lost"])
        self.assertIn("comparing with the monthly snapshot only", out)
        self.assertIn("in the monthly snapshot", out)
        # The monthly snapshot can be weeks old, so one missing live record is not held against it.
        self.assertEqual(self.check(self.database(ults=5), site="gone.json")[0], [])

    def test_command_exit_codes(self):
        snapshot, site = str(self.dir / "backup" / "stats.json"), str(self.dir / "site.json")
        with contextlib.redirect_stdout(io.StringIO()):
            codes = [main(["--db", str(path), "floor", snapshot, "--site", site])
                     for path in (self.dir / "full.db", self.database(ults=5), self.dir / "new.db")]
        self.assertEqual(codes, [0, 4, 3])


if __name__ == "__main__":
    unittest.main()
