"""Conditions in the update workflow that would silently do the wrong thing."""
import pathlib
import re
import unittest

GITHUB = pathlib.Path(__file__).resolve().parent.parent / ".github"


class ConditionTests(unittest.TestCase):
    def test_a_missing_output_is_not_mistaken_for_zero(self):
        """GitHub compares a missing value with '0' as numbers, and missing becomes 0. So "count == '0'" is true
        for a step that never ran. Unguarded, that puts an old backup over the newer database on every run."""
        checked = 0
        for file in GITHUB.rglob("*.yml"):
            for number, line in enumerate(file.read_text().splitlines(), 1):
                if not line.strip().removeprefix("- ").startswith("if:"):
                    continue
                for step in re.findall(r"(?<!format\('\{0\}', )steps\.([\w-]+)\.outputs\.[\w-]+ *[!=]= *'0'", line):
                    checked += 1
                    self.assertIn(f"steps.{step}.outcome == 'success'", line, f"{file.name}:{number}")
        self.assertGreaterEqual(checked, 3)


if __name__ == "__main__":
    unittest.main()
