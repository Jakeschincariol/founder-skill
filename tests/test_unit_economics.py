import contextlib
import io
import json
import math
import os
import shutil
import tempfile
import unittest

from _load import load, example

ue = load("founder-cfo", "unit_economics")


def spec():
    with open(example("founder-cfo", "example.json"), encoding="utf-8") as fh:
        return json.load(fh)


class UnitEconomics(unittest.TestCase):
    def test_example_reproduces_the_plan(self):
        a = ue.analyse(spec())
        self.assertAlmostEqual(a["contribution"], 4.76, places=2)
        self.assertEqual(round(a["margin_at_plan"] * 100), 38)
        self.assertEqual(math.ceil(a["breakeven_per_day"]), 186)
        self.assertEqual(round(a["year1_profit"]), 93926)
        self.assertEqual(a["startup"], 25280)
        self.assertEqual(a["payback_month"], 8)
        self.assertEqual(round(a["cash_needed"]), 34092)
        self.assertFalse(a["cash_still_falling"])
        # the example plans 383 a day, but its year-1 ramp peaks at 292: say so
        self.assertEqual(len(a["flags"]), 1)
        self.assertIn("never reaches the plan volume", a["flags"][0])
        self.assertEqual(round(a["margin_month12"] * 100), 27)

    def test_price_below_variable_cost_is_flagged(self):
        s = spec()
        s["price"] = 1.50
        a = ue.analyse(s)
        self.assertTrue(math.isinf(a["breakeven_per_day"]))
        self.assertTrue(any("loses money" in f for f in a["flags"]))

    def test_breakeven_above_capacity_is_flagged(self):
        s = spec()
        s["capacity_per_day"] = 150
        a = ue.analyse(s)
        self.assertTrue(any("capacity is 150" in f for f in a["flags"]))

    def test_what_ifs_move_the_right_way(self):
        base = ue.analyse(spec())
        cheaper = ue.analyse(spec(), price=base["price"] * 0.9)
        fewer = ue.analyse(spec(), volume=0.8)
        self.assertLess(cheaper["year1_profit"], base["year1_profit"])
        self.assertGreater(cheaper["breakeven_per_day"], base["breakeven_per_day"])
        self.assertLess(fewer["year1_profit"], base["year1_profit"])
        self.assertEqual(len(ue.sensitivity(spec())), 4)

    def test_bad_input_is_refused_not_guessed(self):
        s = spec()
        s["ramp_per_day"] = [100] * 11
        with self.assertRaises(ue.NumbersError):
            ue.analyse(s)
        s = spec()
        del s["price"]
        with self.assertRaises(ue.NumbersError):
            ue.analyse(s)
        s = spec()
        s["variable"][0]["cost"] = "lots"
        with self.assertRaises(ue.NumbersError):
            ue.analyse(s)

    def test_report_mentions_the_key_numbers(self):
        s = spec()
        text = ue.report(s, ue.analyse(s))
        for needle in ("$4.76", "186 cups a day", "**38%**", "$93,926", "month 8", "before income tax",
                       "Profit margin in month 12 (292 a day): 27%"):
            self.assertIn(needle, text)

    def test_more_bad_input_is_refused_with_a_message(self):
        cases = [
            {"days_per_month": 0},
            {"days_per_month": 45},
            {"ramp_per_day": ["a"] * 12},
            {"ramp_per_day": [-5] * 12},
            {"plan_per_day": "lots"},
            {"capacity_per_day": 0},
            {"price": "free"},
            {"variable": [{"label": "refund", "cost": -5}]},
            {"variable": [{"label": "card fees", "pct": 2.9}]},
            {"fixed_monthly": [{"label": "rent", "pct": 0.1}]},
            {"fixed_monthly": {"rent": 100}},
        ]
        for change in cases:
            s = spec()
            s.update(change)
            with self.assertRaises(ue.NumbersError, msg=repr(change)):
                ue.analyse(s)
        with self.assertRaises(ue.NumbersError):
            ue.analyse([1, 2, 3])

    def test_zero_volume_has_no_margin_and_valid_json(self):
        s = spec()
        s.update(plan_per_day=0, ramp_per_day=[0] * 12)
        a = ue.analyse(s)
        self.assertIsNone(a["margin_at_plan"])
        self.assertIn("**no volume**", ue.report(s, a))
        d = tempfile.mkdtemp()
        try:
            path = os.path.join(d, "n.json")
            with open(path, "w") as fh:
                json.dump(s, fh)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(ue.main([path, "--json"]), 0)
            self.assertIsNone(json.loads(out.getvalue())["margin_at_plan"])  # strict JSON, no -Infinity
        finally:
            shutil.rmtree(d)

    def test_cash_is_a_floor_when_month_12_still_loses(self):
        s = spec()
        s["ramp_per_day"] = [100] * 12          # under the 186 break-even all year
        a = ue.analyse(s)
        self.assertTrue(a["cash_still_falling"])
        self.assertTrue(any("still rising" in f for f in a["flags"]))
        self.assertIn("**more than", ue.report(s, a))

    def test_card_fees_as_a_share_of_the_price_move_with_it(self):
        s = spec()
        s["variable"][-1] = {"label": "Card fees", "pct": 0.03}
        a = ue.analyse(s)
        self.assertAlmostEqual(a["variable_per_unit"], 1.54 + 0.195, places=3)
        cheaper = ue.analyse(s, price=5.00)
        self.assertAlmostEqual(cheaper["variable_per_unit"], 1.54 + 0.15, places=3)
        self.assertIn("Card fees (3.0% of the price)", ue.report(s, a))
        costlier = dict(ue.sensitivity(s))["Unit costs +15%"]
        self.assertAlmostEqual(costlier["variable_per_unit"], (1.54 + 0.195) * 1.15, places=3)

    def test_what_if_on_the_command_line_labels_its_base_row(self):
        d = tempfile.mkdtemp()
        try:
            path = os.path.join(d, "n.json")
            with open(path, "w") as fh:
                json.dump(spec(), fh)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                ue.main([path, "--volume", "0.8"])
            text = out.getvalue()
            self.assertIn("| This what-if (volume x0.8) |", text)
            self.assertNotIn("| Base plan |", text)
        finally:
            shutil.rmtree(d)


if __name__ == "__main__":
    unittest.main()
