import csv
import json
import os
import shutil
import tempfile
import unittest

from _load import load

vw = load("founder-pricing", "van_westendorp")


def rows(n=40):
    out = []
    for i in range(n):
        k = i / float(n - 1)
        out.append((2.5 + k, 4.0 + k, 6.0 + 1.5 * k, 7.5 + 2 * k))
    return out


class Pricing(unittest.TestCase):
    def test_points_are_ordered_and_inside_the_answers(self):
        res = vw.analyse(rows())
        p = res["points"]
        for k in ("PMC", "PME", "OPP", "IPP"):
            self.assertIsNotNone(p[k], k)
            self.assertTrue(2.5 <= p[k] <= 9.5, (k, p[k]))
        self.assertLess(p["PMC"], p["PME"])
        self.assertLessEqual(p["PMC"], p["OPP"])
        self.assertLessEqual(p["OPP"], p["PME"])

    def test_out_of_order_and_incomplete_rows_are_dropped(self):
        d = tempfile.mkdtemp()
        path = os.path.join(d, "p.csv")
        with open(path, "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(vw.KEYS)
            for r in rows(10):
                w.writerow(r)
            w.writerow((9, 4, 6, 8))       # too cheap above a bargain: out of order
            w.writerow((3, "", 6, 8))      # incomplete
        got, dropped = vw.read(path)
        self.assertEqual((len(got), dropped), (10, 2))

    def test_too_few_answers_is_refused(self):
        with self.assertRaises(vw.PricingError):
            vw.analyse(rows(4))

    def test_one_wild_answer_does_not_move_the_points(self):
        base = vw.analyse(rows())["points"]
        wild = vw.analyse(rows() + [(1.0, 2.0, 5.0, 1000.0)])["points"]
        for k in ("PMC", "PME", "OPP", "IPP"):
            # one buyer in 41 can shift a crossing a little, never by dollars
            self.assertLess(abs(wild[k] - base[k]), 0.25, (k, base[k], wild[k]))

    def test_points_match_a_fine_brute_force(self):
        r = rows()
        res = vw.analyse(r)["points"]
        fine = vw.analyse(r, step=0.001)["points"]
        for k in res:
            self.assertAlmostEqual(res[k], fine[k], delta=0.02, msg=k)

    def test_reads_only_the_buyers_on_the_current_panel(self):
        d = tempfile.mkdtemp()
        try:
            os.makedirs(os.path.join(d, "answers"))
            with open(os.path.join(d, "personas.json"), "w") as fh:
                json.dump([{"id": "P%03d" % i} for i in range(1, 7)], fh)
            for i in range(1, 9):          # P007 and P008 are not on this panel
                with open(os.path.join(d, "answers", "P%03d.json" % i), "w") as fh:
                    json.dump({"price_too_cheap": 2, "price_cheap": 4, "price_expensive": 6,
                               "price_too_expensive": 8}, fh)
            got, dropped = vw.read(os.path.join(d, "answers"))
            self.assertEqual((len(got), dropped), (6, 0))
        finally:
            shutil.rmtree(d)

    def test_report_places_the_price(self):
        res = vw.analyse(rows())
        self.assertIn("**inside** the acceptable range", vw.report(res, 0, price=6.5))
        self.assertIn("**above** the acceptable range", vw.report(res, 0, price=40))


if __name__ == "__main__":
    unittest.main()
