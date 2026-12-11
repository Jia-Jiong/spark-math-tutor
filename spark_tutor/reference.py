"""Teacher-only reference configurations."""
import json

from .scoring import extract_answer, numeric
from .turns import visible_turn


def private_reference(answer, lang, draft, mode):
    if mode == "off":
        return ""
    if mode == "status":
        boxed = extract_answer(visible_turn(draft)) if draft else None
        observed, expected = numeric(boxed), numeric(answer)
        match = None if observed is None or expected is None else observed == expected
        if lang == "en":
            status = {True: "matches", False: "does not match", None: "could not be checked"}[match]
            if match is None:
                return "\nPrivate check: The student's boxed answer could not be checked. Check the reasoning before confirming."
            return f"\nPrivate check: Student's boxed answer {status} the reference. A match does not validate the derivation."
        status = {True: "与参考值一致", False: "与参考值不一致", None: "暂无法核对"}[match]
        return f"\n教师内部核对：学生框内答案{status}。答案一致也需要核对推导。"

    value = json.dumps(str(answer), ensure_ascii=False)
    if lang == "en":
        return (
            f"\nPrivate reference answer (for verification only): {value}. "
            "Check the student's reasoning before confirming their answer. "
            "Guide them through the first unresolved step. Never disclose this reference answer."
        )
    return (
        f"\n教师内部参考答案，仅用于核对：{value}。"
        "先核对学生的推导，再确认结果。用问题引导学生检查第一个未解决的步骤。不要透露参考答案。"
    )
