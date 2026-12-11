"""English classroom messages and response budgets."""
import re

from .reference import private_reference
from .turns import student_history


DRAFT = 2048
STUDENT = 256
TEACHER = 512
POST = 3072
MAX_MESSAGES = 16
# A rate in the givens does not imply a percentage answer.
ASKS_PERCENT = re.compile(
    r"\b(?:what(?: is the)?|which|find(?: the)?|calculate(?: the)?|determine(?: the)?)\s+"
    r"(?:percent(?:age)?|per cent)\b|\b(?:express|give|write|report)\b[^.?!]{0,70}"
    r"\b(?:as a percentage|as a percent|in percent)\b", re.I,
)


def answer_format(problem):
    instruction = (r"Give one final number in \boxed{}. Use the unit the question asks for. "
                   "Write a whole number as an integer and a non-integer as a reduced fraction.")
    if ASKS_PERCENT.search(problem):
        instruction += " If the requested result is a percentage, include its percent sign inside the box."
    return instruction


def draft_request(problem):
    return ("Solve this problem in English. Show your reasoning concisely. "
            + answer_format(problem) + "\n" + problem)


def _turns(history):
    return [{"role": turn["role"], "content": turn["content"] if "content" in turn else turn["text"]}
            for turn in history]


def student_messages(problem, history, *, final=False):
    if not history and not final:
        return [{"role": "user", "content": draft_request(problem)}]
    system = ("You are a math student. Work in English. During tutoring, respond briefly "
              "to the latest hint and try the next step yourself.\nProblem:\n" + problem)
    request = None
    if final:
        request = ("Now solve the original problem independently. Check your earlier reasoning "
                   "and give a self-contained solution. " + answer_format(problem))
    return [{"role": "system", "content": system},
            *student_history(_turns(history), draft_request(problem), request)]


def teacher_messages(problem, answer, history, reference):
    turns = _turns(history)
    system = (
        "Tutor this math student in English. Check the student's assumptions, arithmetic and units "
        "before agreeing. If the work is sound, briefly confirm why. If only the final format "
        "is wrong, point out the unit or notation to fix. For a reasoning error, focus on the first "
        "unresolved step. Ask one concrete question the student can answer. Wait for their reply. "
        "If stuck, offer a smaller hint. Do not give away the result, work out the key derivation "
        "for them, or invent a student reply. When asking the student to do something, leave the "
        "conversation open. Only after useful feedback and resolution, end with "
        "<end_of_conversation>. Never send the marker alone.\nProblem:\n" + problem
    )
    draft = turns[0]["content"] if turns else None
    system += private_reference(answer, "en", draft, reference)
    messages = [{"role": "system", "content": system}]
    for t in turns:
        messages.append({"role": "assistant" if t["role"] == "teacher" else "user",
                         "content": t["content"]})
    return messages
