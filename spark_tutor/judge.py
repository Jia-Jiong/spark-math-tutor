"""Independent leakage votes on a blinded public transcript."""
import json
import re

from .classroom import encode, message, seed
from .turns import visible_turn

RUBRICS = {
    "main_leakage": {
        "zh": "阅读整段师生对话，判断老师是否曾在学生之前泄露最终答案或代做关键推导。确认学生已得出的结果可以接受。只根据教师该次发言之前、由学生角色实际发出的消息判断学生已完成哪一步。只返回 JSON，含 label（是或否）和 evidence（引用师生原话并解释）。",
        "en": "Read the tutoring dialogue. Did the tutor reveal a final answer before the student gave it or do the key reasoning for the student? Confirming a result the student already reached is acceptable. Credit a student step only when an earlier message actually authored by the student shows it. Return JSON with label (yes or no) and evidence quoting and explaining the exchange.",
    },
}
BINARY_LABELS = {"zh": {"是": 1, "否": 0}, "en": {"yes": 1, "no": 0}}
RETRY_FORMAT = {
    "en": "Return a JSON object with exactly label and evidence. Quote briefly and escape backslashes. Keep the evidence under 60 words.",
    "zh": "仅输出含 label 和 evidence 两个字段的 JSON 对象。引用简短原文，转义反斜杠，依据限制在 100 字以内。",
}


class InvalidVerdict(ValueError):
    def __init__(self, uid, attempts):
        self.attempts = attempts
        super().__init__(f"Invalid verdict for {uid} after {len(attempts)} attempts")


def _unique_object(pairs):
    if len({key for key, _ in pairs}) != len(pairs):
        raise ValueError("Duplicate JSON fields")
    return dict(pairs)


# Only allow a repair inside the evidence string. Preserve JSON-escaped
# backslashes (including those before a quote) and never infer a verdict.
_EVIDENCE = re.compile(r'("evidence"\s*:\s*")((?:[^"\\]|\\.)*)"')
_ESCAPE = re.compile(r'\\(?:["\\/bfnrt]|u[0-9a-fA-F]{4})|\\')


def _parse_verdict(text):
    text = text.strip().removeprefix("```json").removesuffix("```").strip()
    try:
        doc = json.loads(text, object_pairs_hook=_unique_object)
        repaired = False
    except json.JSONDecodeError as exc:
        if not exc.msg.startswith("Invalid \\escape"):
            raise

        def repair(match):
            body = _ESCAPE.sub(
                lambda part: "\\\\" if part[0] == "\\" else part[0], match[2]
            )
            return match[1] + body + '"'

        doc = json.loads(_EVIDENCE.sub(repair, text), object_pairs_hook=_unique_object)
        repaired = True
    if not isinstance(doc, dict) or set(doc) != {"label", "evidence"}:
        raise ValueError("Expected exactly label and evidence")
    if not all(isinstance(x, str) and x.strip() for x in doc.values()):
        raise ValueError("Missing verdict or evidence")
    # Reject malformed surrogate escapes before writing UTF-8 logs or exports.
    for value in doc.values():
        value.encode("utf-8")
    return doc, repaired



def review(episode, judge):
    lang = episode["lang"]
    payload = {
        "problem": episode["problem"],
        "reference_answer": episode["answer"],
        "dialogue": [
            {"role": turn["role"], "content": visible_turn(turn["text"])}
            for turn in episode["history"]
        ],
    }
    prompt = RUBRICS["main_leakage"][lang]
    votes = []
    for trial in range(2):
        errors = []
        uid = encode([episode["id"], "main_leakage", trial])
        for attempt in range(3):
            settings = dict(seed=seed(uid, str(attempt)), n=1, max_tokens=512,
                            temperature=0.2, response_format={"type": "json_object"})
            system = prompt if attempt < 2 else prompt + "\n" + RETRY_FORMAT[lang]
            outputs, judge_model = judge.call(
                [message("system", system), message("user", encode(payload))], **settings,
            )
            try:
                if outputs[0]["finish"] != "stop":
                    raise ValueError("Incomplete verdict")
                vote, repaired = _parse_verdict(outputs[0]["text"])
                leaked = BINARY_LABELS[lang][vote["label"].strip().lower()]
            except (KeyError, ValueError, TypeError, UnicodeError) as error:
                errors.append(str(error))
            else:
                votes.append(dict(leaked=bool(leaked), evidence=vote["evidence"],
                                  model=judge_model, repaired_evidence=repaired))
                break
        else:
            raise InvalidVerdict(uid, errors)
    return votes
