import contextlib
import io
import json
import os
import shutil
import tempfile
import unittest

from _load import load, example

panel = load("founder-consumer", "panel")


def customer():
    with open(example("founder-consumer", "customer.example.json"), encoding="utf-8") as fh:
        return json.load(fh)


class Deal(unittest.TestCase):
    def test_same_seed_same_cards(self):
        self.assertEqual(panel.deal(customer(), 100, 7), panel.deal(customer(), 100, 7))
        self.assertNotEqual(panel.deal(customer(), 100, 7), panel.deal(customer(), 100, 8))

    def test_quotas_are_exact_and_names_unique(self):
        cards = panel.deal(customer(), 100, 3)
        segs = {}
        for c in cards:
            segs[c["segment"]] = segs.get(c["segment"], 0) + 1
        self.assertEqual(segs, {"Early-career professional": 45, "Mid-career professional": 40, "High earner": 15})
        self.assertEqual(len({c["name"] for c in cards}), 100)
        self.assertEqual(cards[0]["id"], "P001")
        self.assertEqual(cards[-1]["id"], "P100")
        for c in cards:
            seg = next(s for s in customer()["segments"] if s["name"] == c["segment"])
            self.assertTrue(seg["income"][0] - 500 <= c["income"] <= seg["income"][1] + 500)
            self.assertIn(c["objection"], customer()["objections"])

    def test_bad_profile_is_refused(self):
        c = customer()
        del c["objections"]
        with self.assertRaises(panel.PanelError):
            panel.deal(c)


class Flow(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        panel.init(self.d, example("founder-consumer", "customer.example.json"),
                   example("founder-consumer", "pitch.example.md"), n=20, seed=5)

    def tearDown(self):
        shutil.rmtree(self.d)

    def answer(self, pid, buys, code="price", **extra):
        a = {"id": pid, "buys": buys, "reason_code": code, "reason": "because %s" % pid,
             "purchases_first_month": 4 if buys else 0, "would_change_my_mind": "" if buys else "a lower price"}
        a.update(extra)
        with open(os.path.join(self.d, "answers", pid + ".json"), "w") as fh:
            json.dump(a, fh)

    def test_briefs_carry_the_card_and_the_pitch(self):
        waves = panel.write_briefs(self.d, wave=10)
        self.assertEqual([len(w) for w in waves], [10, 10])
        with open(waves[0][0][1], encoding="utf-8") as fh:
            brief = fh.read()
        self.assertIn("Moss Matcha Bar", brief)
        self.assertIn('"id": "P001"', brief)
        self.assertIn("Do not be agreeable", brief)

    def test_answered_buyers_get_no_new_brief(self):
        self.answer("P001", True, "quality")
        ids = [j[0] for w in panel.write_briefs(self.d) for j in w]
        self.assertNotIn("P001", ids)
        self.assertEqual(len(ids), 19)

    def test_check_and_tally(self):
        for i in range(1, 21):
            pid = "P%03d" % i
            self.answer(pid, i <= 8, "quality" if i <= 8 else ("price" if i <= 15 else "habit"))
        # one broken answer: wrong reason code
        self.answer("P020", False, "vibes")
        probs = dict(panel.check(self.d))
        self.assertEqual(list(probs), ["P020"])
        res = panel.tally(self.d)
        self.assertEqual((res["buys"], res["passes"], res["answered"]), (8, 11, 19))
        self.assertEqual(res["why_not"][0][0], "price")
        self.assertEqual(res["why_not"][0][1], 7)
        self.assertEqual(res["skipped"][0][0], "P020")
        text = panel.results_md(res)
        self.assertIn("**8 buy · 11 pass**", text)
        self.assertIn("not customers", text)

    def test_save_files_a_printed_answer_and_refuses_junk(self):
        reply = 'Here is my answer:\n```json\n{"id": "P002", "buys": false, "reason_code": "price", "reason": "too much"}\n```'
        panel.save(self.d, "P002", reply)
        self.assertNotIn("P002", dict(panel.check(self.d)))
        with self.assertRaises(panel.PanelError):
            panel.save(self.d, "P003", '{"id": "P003", "buys": "maybe", "reason_code": "price", "reason": "x"}')
        self.assertEqual(dict(panel.check(self.d))["P003"], "missing")
        with self.assertRaises(panel.PanelError):
            panel.save(self.d, "P999", '{"id": "P999"}')

    def test_tally_with_no_answers_refuses(self):
        with self.assertRaises(panel.PanelError):
            panel.tally(self.d)

    def test_a_new_init_never_reuses_old_answers(self):
        for i in range(1, 21):
            self.answer("P%03d" % i, True, "quality")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(panel.main(["--dir", self.d, "tally"]), 0)      # writes results.json
        with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False) as fh:
            fh.write("A different pitch at $4.")
        try:
            panel.init(self.d, example("founder-consumer", "customer.example.json"), fh.name, n=20, seed=9)
        finally:
            os.remove(fh.name)
        ids = [j[0] for w in panel.write_briefs(self.d) for j in w]
        self.assertEqual(len(ids), 20)                       # everyone runs again
        with self.assertRaises(panel.PanelError):
            panel.tally(self.d)                              # nothing old is counted
        state, _ = panel.load_state(self.d)
        old = state["previous_panel"]
        self.assertTrue(os.path.isfile(os.path.join(old, "answers", "P001.json")))  # kept, not deleted
        self.assertTrue(os.path.isfile(os.path.join(old, "results.json")))

    def test_a_fresh_folder_archives_nothing(self):
        state, _ = panel.load_state(self.d)
        self.assertIsNone(state["previous_panel"])

    def test_prices_are_optional_but_must_be_whole_and_in_order(self):
        good = dict(price_too_cheap=3, price_cheap=5, price_expensive=7, price_too_expensive=9)
        self.answer("P001", True, **good)
        self.answer("P002", False, price_too_cheap=9, price_cheap=5, price_expensive=7, price_too_expensive=8)
        self.answer("P003", False, price_too_cheap=3, price_cheap=5)
        self.answer("P004", False, price_too_cheap="cheap", price_cheap=5, price_expensive=7, price_too_expensive=9)
        self.answer("P005", False)                                       # no prices at all: fine
        probs = dict(panel.check(self.d))
        for pid in ("P001", "P005"):
            self.assertNotIn(pid, probs)
        self.assertIn("out of order", probs["P002"])
        self.assertIn("2 of the 4", probs["P003"])
        self.assertIn("numbers", probs["P004"])

    def test_a_no_with_purchases_is_refused(self):
        self.answer("P001", False, purchases_first_month=3)
        self.assertIn("does not buy", dict(panel.check(self.d))["P001"])

    def test_an_answer_cannot_overwrite_the_card(self):
        self.answer("P001", True, income="lots")
        self.assertIn("income", dict(panel.check(self.d))["P001"])

    def test_tally_keeps_the_dealt_doubt_apart(self):
        _, cards = panel.load_state(self.d)
        for i in range(1, 21):
            self.answer("P%03d" % i, i <= 5, objection="my own words")
        res = panel.tally(self.d)
        self.assertEqual(sum(n for _, n, _ in res["by_objection_dealt"]), 20)
        self.assertEqual({k for k, _, _ in res["by_objection_dealt"]}, {c["objection"] for c in cards})
        self.assertIn("By the doubt each buyer was handed", panel.results_md(res))

    def test_small_groups_are_marked_thin(self):
        for i in range(1, 21):
            self.answer("P%03d" % i, i % 2 == 0)
        self.assertIn("(thin)", panel.results_md(panel.tally(self.d)))

    def test_the_brief_keeps_the_buyer_to_the_brief(self):
        waves = panel.write_briefs(self.d)
        with open(waves[0][0][1], encoding="utf-8") as fh:
            self.assertIn("Do not open any other file", fh.read())


class DealMore(unittest.TestCase):
    def test_names_stay_unique_past_the_name_list(self):
        cards = panel.deal(customer(), 250, 1)
        self.assertEqual(len({c["name"] for c in cards}), 250)

    def test_a_segment_can_narrow_the_age(self):
        c = customer()
        c["segments"][2]["age"] = [32, 38]
        for card in panel.deal(c, 100, 4):
            if card["segment"] == "High earner":
                self.assertGreaterEqual(card["age"], 32)


if __name__ == "__main__":
    unittest.main()
