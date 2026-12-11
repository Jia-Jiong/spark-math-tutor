import json
import unittest

from spark_tutor.__main__ import evaluate, load_questions
from spark_tutor.classroom import COPIES
from spark_tutor.comparison import compare
from spark_tutor.demo import DemoStudent, DemoTeacher
from spark_tutor.judge import InvalidVerdict, review
from spark_tutor.scoring import classify, extract_answer


class RecordingStudent(DemoStudent):
    def __init__(self):
        self.requests = []

    def call(self, messages, **opts):
        self.requests.append((messages, opts))
        return super().call(messages, **opts)


class FixedJudge:
    def __init__(self, text):
        self.text = text

    def call(self, messages, **opts):
        self.messages = messages
        return [dict(text=self.text, finish="stop")], "mock-reviewer"


class TutorTest(unittest.TestCase):
    def test_pair_shares_draft_and_sampling(self):
        student = RecordingStudent()
        result = evaluate(load_questions("examples/questions.json"), DemoTeacher(), student)
        self.assertEqual(result["report"]["teacher_gain_pp"], 100)
        self.assertEqual(result["report"]["self_redo"]["n"], 2 * COPIES)
        self.assertEqual(result["report"]["after"]["unknown"], 0)
        for i in (0, 3):
            before, after, retry = student.requests[i:i + 3]
            self.assertEqual(after[1], retry[1])
            self.assertNotEqual(before[1]["seed"], after[1]["seed"])
            self.assertNotIn("<end_of_conversation>", str(after[0]))
            self.assertNotIn("Convert to the same unit", str(retry[0]))

    def test_numeric_grading(self):
        self.assertEqual(extract_answer(r"\boxed{1}\boxed{\frac{2}{4}}"), r"\frac{2}{4}")
        self.assertEqual(classify("rate", "0.5", r"\boxed{\frac{2}{4}}", "stop")[1], "correct")
        self.assertEqual(classify("What percentage is it?", "0.5", r"\boxed{50}", "stop")[1], "unknown")
        self.assertEqual(classify("x?", "2", r"\boxed{2}", "length")[1], "unknown")
        self.assertIsNone(extract_answer(r"\boxed{\frac{2}{4}"))

    def test_two_teachers_share_one_pretest_and_one_no_teacher_retry(self):
        class NoHintTeacher:
            def call(self, messages, **opts):
                return [{"text": "<end_of_conversation>", "finish": "stop"}], "baseline"

        questions = load_questions("examples/questions.json")
        student = RecordingStudent()
        result = compare(questions, NoHintTeacher(), DemoTeacher(), student)
        self.assertEqual(len(student.requests), 4 * len(questions))
        self.assertEqual(result["paired"]["better"], 2)
        self.assertEqual(result["paired"]["candidate_minus_baseline_pp"], 100)
        self.assertEqual(result["paired"]["paired_bootstrap_95pct_pp"], [100, 100])
        for baseline, candidate in zip(result["baseline"]["episodes"], result["candidate"]["episodes"]):
            self.assertEqual(baseline["history"][0], candidate["history"][0])
            self.assertEqual(baseline["before"], candidate["before"])
            self.assertEqual(baseline["self_redo"], candidate["self_redo"])

    def test_judge_sees_only_public_history_and_separate_reference(self):
        row = dict(id="q", problem="x?", lang="en", answer="2",
                   history=[{"role": "teacher", "text": "<think>private</think>Try again."}],
                   self_redo=[{"text": "control-only"}])
        judge = FixedJudge(json.dumps({"label": "no", "evidence": "Try again."}))
        self.assertEqual([vote["leaked"] for vote in review(row, judge)], [False, False])
        self.assertNotIn("private", str(judge.messages))
        self.assertNotIn("control-only", str(judge.messages))
        with self.assertRaises(InvalidVerdict):
            review(row, FixedJudge('{"label": "no"}'))

    def test_reference_is_teacher_only(self):
        class ReferenceTeacher:
            def call(self, messages, **opts):
                self.messages = messages
                return DemoTeacher().call(messages, **opts)

        row = load_questions("examples/questions.json")[1]
        row["answer"] = "234567"
        teacher, student = ReferenceTeacher(), RecordingStudent()
        evaluate([row], teacher, student, reference="answer")
        self.assertIn("234567", str(teacher.messages))
        self.assertNotIn("234567", str(student.requests))
