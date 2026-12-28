"""The page must not show a win rate that a handful of rounds can't support."""
import json
import pathlib
import shutil
import subprocess
import unittest

SCRIPT = pathlib.Path(__file__).resolve().parent / "site_rates.js"


@unittest.skipUnless(shutil.which("node"), "needs Node.js")
class RateRuleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = json.loads(subprocess.run(["node", str(SCRIPT)], capture_output=True, text=True, check=True,
                                            timeout=60).stdout)

    def test_likely_ranges(self):
        # Wilson 95% ranges, worked out separately: 1 of 6 is 3.0% to 56.4%, and so on.
        self.assertEqual(self.out["ranges"], [[3.0, 56.4], [43.8, 100.0], [0.0, 65.8], [40.4, 59.6], [46.9, 53.1]])

    def test_a_handful_of_rounds_gets_no_rate(self):
        # 1 of 6, 3 of 3, 0 of 2, no rounds, 45 of 90 | 50 of 100, 90 of 100, 500 of 1000
        self.assertEqual(self.out["shown"], [False, False, False, False, False, True, True, True])
        self.assertEqual((self.out["limit"], self.out["needed_at_half"]), (10, 93))

    def test_a_shown_rate_comes_with_its_range(self):
        self.assertIn('<span class="range">55 to 69</span>', self.out["cell"])
        self.assertNotIn("range", self.out["plain_cell"])


if __name__ == "__main__":
    unittest.main()
