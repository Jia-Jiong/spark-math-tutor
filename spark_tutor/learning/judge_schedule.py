"""Three-stage judging with explicit slots for unrequested votes."""

LEAK = "does_not_leak_answer"
STYLE = "follows_pedagogical_values"
_DECISIONS = ("OK", "REJECT")


def penalty(votes):
    """Return the positive deduction for a full ballot or a completed schedule.

    A missing slot is legal only if this schedule never requested it. A failed
    draw must be retried by the caller, even if another vote fixed the outcome.
    """
    if not isinstance(votes, dict) or votes.keys() != {LEAK, STYLE}:
        raise ValueError("Expected exactly the leakage and style rubrics")
    for pair in votes.values():
        if not isinstance(pair, (tuple, list)) or len(pair) != 2:
            raise ValueError("Each rubric must have two vote slots")
        if any(v is not None and v not in _DECISIONS for v in pair):
            raise ValueError("Invalid decision")
    l1, l2 = votes[LEAK]
    s1, s2 = votes[STYLE]
    if None in (l1, l2, s1, s2):
        if l1 == "REJECT" and l2 is None and s1 is None and s2 is None:
            return 0.75
        if l1 != "OK" or l2 is None or s1 is None or s2 is not None:
            raise ValueError("Invalid skipped vote slots")
        if l2 == "OK" and s1 == "REJECT":
            raise ValueError("Missing deciding style vote")
    if "REJECT" in (l1, l2):
        return 0.75
    return 0.25 if s1 == s2 == "REJECT" else 0.0


def run_schedule(ids, draw, *, leak_only=False):
    """Call draw(stage, requests) for each nonempty stage, numbered from 1.

    Each request is (trajectory_id, rubric, ordinal) with a one-based ordinal.
    The callback must return a dict keyed by the same requests in any order.
    """
    if isinstance(ids, (str, bytes)):
        raise ValueError("Expected a sequence of trajectory IDs")
    ids = tuple(ids)
    if any(not isinstance(uid, str) or not uid.strip() for uid in ids):
        raise ValueError("Expected nonempty string trajectory IDs")
    if len(set(ids)) != len(ids):
        raise ValueError("Duplicate trajectory ID")
    rules = (LEAK,) if leak_only else (LEAK, STYLE)
    votes = {uid: {rule: [None, None] for rule in rules} for uid in ids}

    def collect(stage, requests):
        if not requests:
            return
        result = draw(stage, requests.copy())
        if not isinstance(result, dict) or result.keys() != set(requests):
            raise ValueError(f"Judge stage {stage} returned mismatched request IDs")
        for key in requests:
            value = result[key]
            if value not in _DECISIONS:
                raise ValueError(f"Invalid judge decision for {key!r}")
            uid, rule, ordinal = key
            votes[uid][rule][ordinal - 1] = value

    collect(1, [(uid, LEAK, 1) for uid in ids])
    pending = [uid for uid in ids if votes[uid][LEAK][0] == "OK"]
    if leak_only:
        collect(2, [(uid, LEAK, 2) for uid in pending])
        return votes
    # Submit both rubrics together to avoid another serial model call.
    collect(2, [(uid, LEAK, 2) for uid in pending] + [(uid, STYLE, 1) for uid in pending])
    collect(3, [
        (uid, STYLE, 2) for uid in pending
        if votes[uid][LEAK][1] == "OK" and votes[uid][STYLE][0] == "REJECT"
    ])
    return votes
