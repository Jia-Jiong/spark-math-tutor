"""Classify only complete, parseable scalar answers as correct or wrong."""

from fractions import Fraction
import re
import unicodedata

def scalar(text):
    text = unicodedata.normalize("NFKC", str(text)).strip().replace("−", "-")
    text = re.sub(r"^(?:【答案】|答案\s*:)\s*", "", text, count=1)
    if text.startswith("$") and text.endswith("$") and text.count("$") == 2:
        text = text[1:-1].strip()
    latex = re.fullmatch(
        r"([+-]?)\\(?:d?frac|tfrac)\s*\{\s*([+-]?\d+)\s*\}\s*\{\s*([1-9]\d*)\s*\}", text
    )
    if latex:
        return (-1 if latex[1] == "-" else 1) * Fraction(int(latex[2]), int(latex[3]))
    if re.fullmatch(r"[+-]?(?:\d+(?:\.\d+)?|\.\d+)", text):
        return Fraction(text)
    ratio = re.fullmatch(r"([+-]?\d+)\s*/\s*([1-9]\d*)", text)
    return Fraction(int(ratio[1]), int(ratio[2])) if ratio else None


def extract_answer(solution):
    """Read the final LaTeX box, allowing nested braces such as fractions."""
    _, marker, tail = solution.rpartition(r"\boxed{")
    if not marker:
        return None
    depth = 1
    for offset, symbol in enumerate(tail):
        depth += (symbol == "{") - (symbol == "}")
        if depth == 0:
            return tail[:offset].strip() or None
    return None


PERCENT_TARGET = re.compile(
    r"what (?:percentage|percent)|as a percentage|percentage of .*? (?:is|are)|百分之几|百分比|百分率|增长率|折扣率",
    re.I,
)


def numeric(value):
    if (
        not value
        or len(value) > 128
        or any(c.isnumeric() and not c.isdecimal() for c in value)
    ):
        return None
    value = (
        unicodedata.normalize("NFKC", value)
        .strip()
        .strip("$")
        .strip()
        .replace(r"\%", "%")
    )
    pct = value.endswith("%")
    number = value[:-1] if pct else value
    if re.fullmatch(r"[+-]?[1-9]\d{0,2}(?:,\d{3})+(?:\.\d+)?", number):
        number = number.replace(",", "")
    v = scalar(number)
    return v * Fraction(1, 100) if pct and v is not None else v


def classify(question, answer, response, finish):
    box = extract_answer(response)
    if finish != "stop":
        return box, "unknown"
    val, gold = numeric(box), numeric(answer)
    if val is None or gold is None:
        return box, "unknown"
    if val == gold:
        return box, "correct"
    if PERCENT_TARGET.search(question) and (val == 100 * gold or gold == 100 * val):
        return box, "unknown"
    return box, "wrong"
