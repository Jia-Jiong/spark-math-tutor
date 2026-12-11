"""CLI for an offline demo or user-provided inference endpoints."""
import argparse
import json
import os
from pathlib import Path

from .classroom import dialogue, math_report, solve
from .comparison import compare
from .demo import DemoStudent, DemoTeacher
from .endpoint import Endpoint
from .judge import review


def load_questions(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, list) or not data:
        raise ValueError("Expected a nonempty JSON list of questions")
    ids = set()
    for row in data:
        if not isinstance(row, dict) or any(
            not isinstance(row.get(k), str) or not row[k].strip()
            for k in ("id", "lang", "problem", "answer")
        ):
            raise ValueError("Each question needs nonempty id, lang, problem and answer")
        if row["id"] in ids or row["lang"] not in {"en", "zh"}:
            raise ValueError("Expected unique IDs and language en or zh")
        ids.add(row["id"])
    return data


def evaluate(questions, teacher, student, *, reference="off", judge=None):
    episodes = [dialogue(teacher, student, row, solve(student, row), reference=reference)
                for row in questions]
    report = math_report(episodes)
    if judge is not None:
        for episode in episodes:
            episode["leakage_votes"] = review(episode, judge)
        votes = [[vote["leaked"] for vote in e["leakage_votes"]] for e in episodes]
        report["leakage_review"] = {
            "any_vote_flagged": sum(any(pair) for pair in votes),
            "both_votes_flagged": sum(all(pair) for pair in votes),
            "split_votes": sum(pair[0] != pair[1] for pair in votes),
            "classrooms": len(votes),
        }
    return {"report": report, "episodes": episodes}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="mode", required=True)
    demo = commands.add_parser("demo", help="run both sample questions without a model")
    demo.add_argument("--questions", default="examples/questions.json")
    run = commands.add_parser("evaluate", help="run paired evaluation through model endpoints")
    run.add_argument("--questions", required=True)
    for role in ("teacher", "student", "judge"):
        run.add_argument(f"--{role}-url", required=role != "judge")
        run.add_argument(f"--{role}-model", required=role != "judge")
    run.add_argument("--reference", choices=("off", "status", "answer"), default="off")
    paired = commands.add_parser("compare", help="compare two teachers on shared student drafts")
    paired.add_argument("--questions", required=True)
    for role in ("baseline", "candidate", "student"):
        paired.add_argument(f"--{role}-url", required=True)
        paired.add_argument(f"--{role}-model", required=True)
    paired.add_argument("--reference", choices=("off", "status", "answer"), default="off")
    args = parser.parse_args()
    try:
        data = load_questions(args.questions)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    def endpoint(role):
        return Endpoint(getattr(args, f"{role}_url"), getattr(args, f"{role}_model"),
                        os.getenv(f"SPARK_{role.upper()}_TOKEN"))

    if args.mode == "demo":
        result = evaluate(data, DemoTeacher(), DemoStudent())
    elif args.mode == "compare":
        result = compare(data, endpoint("baseline"), endpoint("candidate"), endpoint("student"),
                         reference=args.reference)
    else:
        if bool(args.judge_url) != bool(args.judge_model):
            parser.error("Provide both --judge-url and --judge-model, or neither")
        result = evaluate(data, endpoint("teacher"), endpoint("student"),
                          judge=endpoint("judge") if args.judge_url else None,
                          reference=args.reference)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
