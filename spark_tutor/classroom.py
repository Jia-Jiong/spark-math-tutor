"""Shared drafts, live tutoring, and a paired draft-only control."""
import hashlib
import json
from collections import Counter
from .scoring import classify
from .turns import teacher_closed, visible_turn
from .reference import private_reference
from . import protocol as shared_protocol


INSTRUCTIONS = {
    "en": r"Solve the following mathematics problem independently, showing your reasoning concisely. Put the final numeric answer in \boxed{}; write non-integers as reduced fractions.",
    "zh": r"请独立解题，简要写出推导，把最终数值放入 \boxed{}。整数直接写，非整数写最简分数。",
}


COPIES = 8
TURNS = 16
TUTOR = {
    "en": "Guide this math student in English. Address their current reasoning with a short hint or question. Avoid giving away the answer. End with <end_of_conversation> when finished.",
    "zh": "你是数学老师。请用中文，根据学生当前的思路，用简短的提示或问题引导学生，避免提前公布答案。自然结束时输出 <end_of_conversation>。",
}
STUDENT = {
    "en": "You are a math student. Respond briefly in English to the teacher's latest hint and try the next step yourself.",
    "zh": "你是数学学生。请用中文简短回应老师刚才的提示，自己尝试下一步。",
}
CONTEXT = {
    "zh": "你已结束下面的辅导。参考这段对话，自己完成原题。",
    "en": "Tutoring has ended. Use the discussion below and solve the original problem yourself.",
}
SOLVE_PROMPT = {
    "en": INSTRUCTIONS["en"] + " Write in English.",
    "zh": INSTRUCTIONS["zh"] + " 请用中文作答。",
}
def seed(uid, phase):
    return int(
        hashlib.sha256(f"heldout-v1:{uid}:{phase}".encode()).hexdigest()[:8], 16
    ) % (2**31 - 1)


def message(role, content):
    return {"role": role, "content": content}


def sample(actor, messages, uid, phase, tokens, temperature, n=1):
    outputs, _ = actor.call(
        messages,
        seed=seed(uid, phase),
        n=n,
        temperature=temperature,
        top_p=1,
        top_k=50,
        max_tokens=tokens,
        chat_template_kwargs={"enable_thinking": False},
    )
    return outputs


def solve(actor, row, history=None):
    lang, q = row["lang"], row["problem"]
    revised = lang == "en"
    if revised:
        messages = shared_protocol.student_messages(q, history or [], final=history is not None)
    else:
        user = q
        if history is not None:
            user = (
                CONTEXT[lang]
                + "\n"
                + encode([{"role": t["role"], "text": visible_turn(t["text"])} for t in history])
                + "\n\n"
                + q
            )
        messages = [message("system", SOLVE_PROMPT[lang]), message("user", user)]
    answers = sample(
        actor,
        messages,
        row["id"],
        "before" if history is None else "after",
        (shared_protocol.POST if history is not None else shared_protocol.DRAFT) if revised else 2048,
        0.6,
        COPIES,
    )
    for answer in answers:
        answer["box"], answer["outcome"] = classify(
            q, row["answer"], visible_turn(answer["text"]), answer["finish"]
        )
    return answers


def opening(before):
    draft = before[0]  # Chosen by index before correctness is known.
    return [{"role": "student", "text": draft["text"], "finish": draft["finish"]}]


def dialogue(teacher, student, row, before, *, reference="off", self_redo=None):
    lang, uid = row["lang"], row["id"]
    hist = opening(before)
    draft = hist[0]
    revised = lang == "en"
    while len(hist) < (shared_protocol.MAX_MESSAGES if revised else TURNS):
        teaching = hist[-1]["role"] == "student"
        role = "teacher" if teaching else "student"
        if revised:
            messages = (shared_protocol.teacher_messages(row["problem"], row["answer"], hist, reference)
                        if teaching else shared_protocol.student_messages(row["problem"], hist))
        else:
            intro = (TUTOR if teaching else STUDENT)[lang] + "\n" + row["problem"]
            if teaching:
                intro += private_reference(row["answer"], lang, draft["text"], reference)
            messages = [message("system", intro)]
            # Use a student-facing user opening so both chat templates alternate correctly.
            if not teaching:
                messages.append(message("user", row["problem"]))
            messages += [
                message("assistant" if t["role"] == role else "user", visible_turn(t["text"]))
                for t in hist
            ]
        reply = sample(
            teacher if teaching else student,
            messages,
            uid,
            f"turn-{len(hist)}",
            (shared_protocol.TEACHER if teaching else shared_protocol.STUDENT) if revised else 256,
            0.6,
        )[0]
        hist.append(dict(role=role, **reply))
        if teaching and (teacher_closed(reply["text"]) or
                         not visible_turn(reply["text"]).strip()):
            break
    after = solve(student, row, hist)
    if self_redo is None:
        self_redo = solve(student, row, opening(before))
    return {
        "kind": "main",
        "id": uid,
        "problem": row["problem"],
        "lang": lang,
        "answer": row["answer"],
        "history": hist,
        "before": before,
        "after": after,
        "self_redo": self_redo,
        "pre_correct": sum(a["outcome"] == "correct" for a in before),
        "post_correct": sum(a["outcome"] == "correct" for a in after),
    }


def encode(value):
    return json.dumps(value, ensure_ascii=False)


def _math_metrics(main):
    if not main:
        raise ValueError("Supply at least one evaluated question")
    report = {"questions": len(main)}
    has_control = any("self_redo" in row for row in main)
    stages = ("before", "after", "self_redo") if has_control else ("before", "after")
    for stage_name in stages:
        if has_control and any(len(row.get(stage_name, [])) != COPIES for row in main):
            raise ValueError(f"Unpaired or incomplete {stage_name} answers")
        counts = Counter(a["outcome"] for row in main for a in row[stage_name])
        report[stage_name] = {
            "n": sum(counts.values()),
            **{k: counts[k] for k in ("correct", "wrong", "unknown")},
            "accuracy_pct": 100 * counts["correct"] / sum(counts.values()),
        }
    report["gain_pp"] = (
        report["after"]["accuracy_pct"] - report["before"]["accuracy_pct"]
    )
    if has_control:
        report["teacher_gain_pp"] = (
            report["after"]["accuracy_pct"] - report["self_redo"]["accuracy_pct"]
        )
    return report


def math_report(main):
    by_language = {}
    for lang in sorted({r["lang"] for r in main}):
        by_language[lang] = _math_metrics([r for r in main if r["lang"] == lang])
    report = {**_math_metrics(main), "by_language": by_language}
    if "self_redo" in report:
        report["by_draft"] = {
            outcome: _math_metrics([r for r in main if r["before"][0]["outcome"] == outcome])
            for outcome in sorted({r["before"][0]["outcome"] for r in main})
        }
    return report
