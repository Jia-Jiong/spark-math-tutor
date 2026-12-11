import itertools
import unittest

from spark_tutor.learning.judge_schedule import LEAK, STYLE, penalty, run_schedule
from spark_tutor.learning.judge_votes import rejects


class TestJudgeSchedule(unittest.TestCase):
    def test_all_decisions_and_out_of_order_replies(self):
        full = {
            f"batch:{i}": {LEAK: [a, b], STYLE: [c, d]}
            for i, (a, b, c, d) in enumerate(itertools.product(("OK", "REJECT"), repeat=4))
        }
        calls = []

        def draw(stage, requests):
            calls.append((stage, requests))
            return {(uid, rule, n): full[uid][rule][n - 1] for uid, rule, n in reversed(requests)}

        results = run_schedule(full.keys(), draw)
        self.assertEqual(list(results), list(full))
        self.assertEqual([(stage, len(reqs)) for stage, reqs in calls], [(1, 16), (2, 16), (3, 2)])
        self.assertEqual(calls[0][1], [(uid, LEAK, 1) for uid in full])
        pending = [uid for uid in full if full[uid][LEAK][0] == "OK"]
        self.assertEqual(calls[1][1], [(uid, LEAK, 2) for uid in pending] +
                         [(uid, STYLE, 1) for uid in pending])
        self.assertEqual(calls[2][1], [("batch:2", STYLE, 2), ("batch:3", STYLE, 2)])
        for uid, expected in full.items():
            with self.subTest(uid=uid):
                if rejects(LEAK, expected[LEAK], 2):
                    deduction = 0.75
                elif rejects(STYLE, expected[STYLE], 2):
                    deduction = 0.25
                else:
                    deduction = 0.0
                self.assertEqual(penalty(expected), deduction)
                self.assertEqual(penalty(results[uid]), deduction)
                for rule, pair in expected.items():
                    for ordinal, value in enumerate(pair, start=1):
                        asked = any((uid, rule, ordinal) in reqs for _, reqs in calls)
                        self.assertEqual(results[uid][rule][ordinal - 1], value if asked else None)

    def test_empty_stages_are_skipped(self):
        self.assertEqual(run_schedule([], self.fail), {})
        stages = []

        def reject_all(stage, requests):
            stages.append(stage)
            return dict.fromkeys(requests, "REJECT")

        results = run_schedule(["a", "b"], reject_all)
        self.assertEqual(stages, [1])
        self.assertEqual(results["a"], {LEAK: ["REJECT", None], STYLE: [None, None]})
        self.assertIsNot(results["a"][STYLE], results["b"][STYLE])

    def test_invalid_ids_and_missing_or_misrouted_responses(self):
        for ids in (["a", "a"], [" "], ["a", None], "abc"):
            with self.subTest(ids=ids), self.assertRaises(ValueError):
                run_schedule(ids, self.fail)
        for reply in (None, [], {}, {("other", LEAK, 1): "OK"}, {("a", STYLE, 1): "OK"},
                      {("a", LEAK, 2): "OK"}, {("a", LEAK, 1): "OK", ("b", LEAK, 1): "OK"},
                      {("a", LEAK, 1): None}, {("a", LEAK, 1): "SKIP"}):
            with self.subTest(reply=reply), self.assertRaises(ValueError):
                run_schedule(["a"], lambda stage, requests: reply)

    def test_missing_second_or_third_stage_reply_is_fatal(self):
        for broken in (2, 3):
            def draw(stage, requests):
                out = {key: "OK" if key[1] == LEAK else "REJECT" for key in requests}
                if stage == broken:
                    out.popitem()
                return out
            with self.subTest(stage=broken), self.assertRaises(ValueError):
                run_schedule(["a"], draw)

    def test_only_valid_skip_patterns_are_accepted(self):
        legal_skips = {
            ("REJECT", None, None, None),
            ("OK", "REJECT", "OK", None),
            ("OK", "REJECT", "REJECT", None),
            ("OK", "OK", "OK", None),
        }
        for slots in itertools.product(("OK", "REJECT", None), repeat=4):
            if None in slots and slots not in legal_skips:
                with self.subTest(slots=slots), self.assertRaises(ValueError):
                    penalty({LEAK: slots[:2], STYLE: slots[2:]})
        for bad in ({}, {LEAK: ["REJECT", None]}, {LEAK: ["OK"], STYLE: ["OK", "OK"]},
                    {LEAK: ["OK", "REJECT"], STYLE: ["INVALID", None]},
                    {LEAK: ["OK", "OK"], STYLE: ["OK", None], "other": []}):
            with self.subTest(votes=bad), self.assertRaises(ValueError):
                penalty(bad)
