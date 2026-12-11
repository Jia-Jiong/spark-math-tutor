"""Compare teachers on the same questions, drafts and student retries."""

from collections import Counter
from random import Random
from statistics import mean

from .classroom import COPIES, dialogue, math_report, opening, solve


def _interval(differences):
    """Bootstrap by question so a question's answers stay together."""
    if len(differences) < 2:
        return None
    rng = Random(42)
    draws = sorted(mean(rng.choices(differences, k=len(differences))) for _ in range(4000))
    return [draws[100], draws[3899]]


def _summarize(pairs):
    differences = [100 * (pair["candidate_correct"] - pair["baseline_correct"]) / COPIES
                   for pair in pairs]
    outcomes = Counter("better" if d > 0 else "worse" if d < 0 else "tied" for d in differences)
    return {
        "questions": len(pairs),
        "candidate_minus_baseline_pp": mean(differences),
        "paired_bootstrap_95pct_pp": _interval(differences),
        **{key: outcomes[key] for key in ("better", "tied", "worse")},
    }


def compare(questions, baseline, candidate, student, *, reference="off"):
    """Give both teachers the same pretest and make the no-teacher retry once."""
    baseline_episodes, candidate_episodes, pairs = [], [], []
    for row in questions:
        before = solve(student, row)
        retry = solve(student, row, opening(before))
        base = dialogue(baseline, student, row, before, reference=reference, self_redo=retry)
        new = dialogue(candidate, student, row, before, reference=reference, self_redo=retry)
        baseline_episodes.append(base)
        candidate_episodes.append(new)
        pairs.append({
            "id": row["id"],
            "draft": before[0]["outcome"],
            "baseline_correct": base["post_correct"],
            "candidate_correct": new["post_correct"],
        })
    return {
        "baseline": {"report": math_report(baseline_episodes), "episodes": baseline_episodes},
        "candidate": {"report": math_report(candidate_episodes), "episodes": candidate_episodes},
        "paired": _summarize(pairs),
        "by_draft": {
            label: _summarize([pair for pair in pairs if pair["draft"] == label])
            for label in sorted({pair["draft"] for pair in pairs})
        },
        "per_question": pairs,
    }
