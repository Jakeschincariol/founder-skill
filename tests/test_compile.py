import contextlib
import io
import json
import os
import shutil
import tempfile
import unittest

from _load import load, example

plan = load("founder-plan", "compile")


class Compile(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        with open(os.path.join(self.d, "idea.md"), "w") as fh:
            fh.write("# Moss Matcha Bar\n\nA walk-in matcha cafe on King St W.\n")

    def tearDown(self):
        shutil.rmtree(self.d)

    def numbers(self, **change):
        with open(example("founder-cfo", "example.json")) as fh:
            s = json.load(fh)
        s.update(change)
        with open(os.path.join(self.d, "numbers.json"), "w") as fh:
            json.dump(s, fh)

    def panel(self, buys, n=100):
        os.makedirs(os.path.join(self.d, "panel"), exist_ok=True)
        with open(os.path.join(self.d, "panel", "results.json"), "w") as fh:
            json.dump({"buys": buys, "passes": n - buys, "answered": n, "buy_rate": buys / float(n)}, fh)

    def test_no_numbers_is_incomplete(self):
        v, text = plan.compile_plan(self.d)
        self.assertEqual(v, "Incomplete")
        self.assertIn("run /founder-cfo", text)

    def test_good_numbers_and_panel_is_profitable(self):
        self.numbers()
        self.panel(40)
        v, text = plan.compile_plan(self.d)
        self.assertEqual(v, "Profitable")
        self.assertTrue(text.startswith("# Moss Matcha Bar · Business plan"))
        self.assertIn("| Profit margin at plan | 38% per cup |", text)
        self.assertIn("40 buy · 60 pass", text)
        # the panel ran (results.json) but results.md is missing: re-tally, do not re-run the buyers
        self.assertIn("- The buyer panel: results.md is missing: run `panel.py tally`", text)
        self.assertNotIn("- The buyer panel: run /founder-consumer", text)
        self.assertIn("⚠ Year 1 never reaches the plan volume", text)

    def test_a_weak_panel_means_not_yet(self):
        self.numbers()
        self.panel(12)
        v, text = plan.compile_plan(self.d)
        self.assertEqual(v, "Not yet")
        self.assertIn("✗ 12 of 100 simulated buyers buy", text)

    def test_losing_money_means_not_yet(self):
        self.numbers(price=3.00)
        v, _ = plan.compile_plan(self.d)
        self.assertEqual(v, "Not yet")

    def test_breakeven_above_capacity_means_not_yet(self):
        self.numbers(capacity_per_day=150)
        self.panel(40)
        v, text = plan.compile_plan(self.d)
        self.assertEqual(v, "Not yet")
        self.assertIn("✗ Break-even is 186 cups a day against a capacity of 150", text)

    def test_no_panel_is_incomplete_not_profitable(self):
        self.numbers()
        v, text = plan.compile_plan(self.d)
        self.assertEqual(v, "Incomplete")
        self.assertIn("? No buyer panel yet: run /founder-consumer", text)

    def test_a_tiny_panel_does_not_count(self):
        self.numbers()
        self.panel(9, n=10)                                   # 90% buy, but only 10 answers
        v, text = plan.compile_plan(self.d)
        self.assertEqual(v, "Incomplete")
        self.assertIn("only 10 buyers answered", text)

    def test_a_panel_on_an_older_pitch_does_not_count(self):
        self.numbers()
        self.panel(40)
        with open(os.path.join(self.d, "panel", "panel.json"), "w") as fh:
            json.dump({"pitch": "Matcha at $6.50."}, fh)
        with open(os.path.join(self.d, "pitch.md"), "w") as fh:
            fh.write("Matcha at $6.50, with a free second cup this week.\n")
        v, text = plan.compile_plan(self.d)
        self.assertEqual(v, "Incomplete")
        self.assertIn("tested an older pitch", text)
        with open(os.path.join(self.d, "pitch.md"), "w") as fh:
            fh.write("Matcha at $6.50.\n")                 # same pitch: it counts again
        self.assertEqual(plan.compile_plan(self.d)[0], "Profitable")

    def test_bad_numbers_are_reported_not_a_crash(self):
        self.panel(40)
        for change in ({"days_per_month": 0}, {"plan_per_day": None, "ramp_per_day": None}):
            self.numbers(**change)
            if change.get("ramp_per_day", 1) is None:
                with open(os.path.join(self.d, "numbers.json")) as fh:
                    s = json.load(fh)
                del s["plan_per_day"], s["ramp_per_day"]
                with open(os.path.join(self.d, "numbers.json"), "w") as fh:
                    json.dump(s, fh)
            v, text = plan.compile_plan(self.d)
            self.assertEqual(v, "Incomplete", change)
            self.assertIn("numbers.json has a problem", text)
        with open(os.path.join(self.d, "numbers.json"), "w") as fh:
            fh.write("{not json")
        self.assertIn("not valid JSON", plan.compile_plan(self.d)[1])

    def test_hashtags_and_code_are_not_turned_into_headings(self):
        self.numbers()
        with open(os.path.join(self.d, "marketing.md"), "w") as fh:
            fh.write("# Marketing\n\n## Week 1\n\nCaption:\n#matcha #toronto\n\n```bash\n# run this\n```\n")
        _, text = plan.compile_plan(self.d)
        self.assertIn("\n#matcha #toronto\n", text)
        self.assertIn("\n# run this\n", text)
        self.assertIn("\n### Week 1\n", text)

    def test_check_exit_code(self):
        self.numbers()
        self.panel(40)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(plan.main(["--dir", self.d, "--check"]), 0)
            self.panel(10)
            self.assertEqual(plan.main(["--dir", self.d, "--check"]), 1)


if __name__ == "__main__":
    unittest.main()
