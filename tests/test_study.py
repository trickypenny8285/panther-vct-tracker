import os
import unittest

try:
    import numpy as np
    import pandas as pd
    from study import build, stats
except ImportError:  # the site itself needs no packages; the study does
    if os.environ.get("REQUIRE_STUDY_TESTS"):  # set on GitHub, so a missing package can't pass as a skip
        raise
    np = None


@unittest.skipIf(np is None, "study packages are not installed")
class StudyTests(unittest.TestCase):
    def fake(self, seed=1, effect=0.0):
        """40 teams with known strengths; `effect` is the true bonus for carrying a feature."""
        rng = np.random.default_rng(seed)
        s = rng.normal(0, 0.12, 40)
        rows = []
        for i in range(1500):
            a, b = rng.choice(40, 2, replace=False)
            f = int(rng.integers(-1, 2))
            share = 0.5 + (s[a] - s[b]) / 2 + effect * f + rng.normal(0, 0.1)
            score = np.clip(share, 0.02, 0.98)
            rows.append(dict(series=str(i // 2), game=str(i), team=f"t{a}", opp=f"t{b}", score=score,
                             opp_score=1 - score, holdout=i % 10 < 3, feature=f, true=s[a] - s[b]))
        return pd.DataFrame(rows)

    def test_strength_recovers_known_gaps(self):
        d = self.fake()
        one, _, _, _ = stats.strength(d)
        self.assertGreater(np.corrcoef(one.set_index("game").gap[d.game], d.true)[0, 1], 0.95)

    def test_regression_recovers_effect_and_covers_it(self):
        hits = 0
        for seed in range(40):
            d = self.fake(seed, 0.02)
            f = stats.ols(d.score, [d.feature, d.true], d.series)
            hits += f.ci()[0] <= 0.02 <= f.ci()[1]
        self.assertGreaterEqual(hits, 34)

    def test_absorbing_equals_dummies(self):
        d = self.fake()
        g = np.arange(len(d)) % 7
        dummies = [(g == i).astype(float) for i in range(7)]
        a = stats.ols(d.score, [d.feature, d.true], d.series, absorb=g)
        b = stats.ols(d.score, [d.feature, d.true, *dummies], d.series, absorb=None, intercept=False)
        np.testing.assert_allclose(a.beta, b.beta[:2])
        np.testing.assert_allclose(a.se, b.se[:2])

    def test_holm(self):
        np.testing.assert_allclose(stats.holm([0.01, 0.04, 0.03]), [0.03, 0.06, 0.06])

    def test_comeback(self):
        self.assertEqual(stats.comeback_if_even(12, 12), 0.5)
        self.assertEqual(stats.comeback_if_even(12, 11), 0.75)
        self.assertAlmostEqual(stats.comeback_if_even(11, 12), 0.25)

    def test_duration(self):
        self.assertEqual(build.seconds("PT1M28.5S"), 88.5)
        self.assertEqual(build.seconds("PT56S"), 56)
        self.assertIsNone(build.seconds(None))


if __name__ == "__main__":
    unittest.main()
