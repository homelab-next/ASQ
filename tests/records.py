"""Records of the four kinds, written to the design's schemas, for the tests to build folders from."""
from asqlib import canon

HEX = "ab" * 32
HEX2 = "cd" * 32
KEYS = {
    "question": ("kind", "text", "asked-by", "answerable-by", "why", "blocks", "priority", "due", "triage", "replaces",
                 "defaults", "gap_notes", "created", "content_hash", "block_checks"),
}


def question(n=1, **kw):
    record = {
        "schema": "asq-question/1", "id": f"ASQ-{n:04d}", "kind": "PIR", "text": f"Which hosts run service number {n}?",
        "asked-by": "hunt", "answerable-by": "intel-desk", "why": "Blocks a plan.", "blocks": [], "priority": "normal",
        "due": None, "triage": None, "replaces": None, "defaults": [], "gap_notes": [], "created": "2026-01-02",
        "content_hash": "", "block_checks": []}
    record.update(kw)
    record["content_hash"] = canon.sha256({k: v for k, v in record.items() if k != "content_hash"})
    return record


def hash_of(record):
    """The hash a record is bound by: a question's is its content_hash (the others fields, design 1.1)."""
    if record.get("schema") == "asq-question/1":
        return canon.sha256({k: v for k, v in record.items() if k != "content_hash"})
    return canon.sha256(record)


def assignment(n, of, **kw):
    record = {"schema": "asq-assignment/1", "id": f"ASG-{n:04d}", "question": of["id"], "question_sha256": hash_of(of),
              "to": "intel-desk", "by": "A. Lead", "date": "2026-01-03", "due": None}
    record.update(kw)
    return record


def answer(n, of, **kw):
    record = {"schema": "asq-answer/1", "id": f"ANS-{n:04d}", "question": of["id"], "question_sha256": hash_of(of),
              "text": "Two sites.", "by": "A. Analyst", "by_model": False, "date": "2026-01-04", "evidence": [HEX],
              "confidence": "medium", "defaults": [], "gap_notes": []}
    record.update(kw)
    return record


def decision(n, of, word="accept", date="2026-01-05", **kw):
    """of: the answer record the decision is about (its hash is taken from it as it is)."""
    record = {"schema": "asq-decision/1", "id": f"DEC-{n:04d}", "question": of["question"], "answer": of["id"],
              "answer_sha256": hash_of(of), "decision": word, "by": "B. Person", "date": date,
              "reason": "no" if word == "reject" else None}
    record.update(kw)
    return record


FOLDERS = {"ASQ": "questions", "ASG": "assignments", "ANS": "answers", "DEC": "decisions"}


def put(root, *records):
    """Write each record under root in its folder, as <id>.json."""
    from .support import write
    for record in records:
        write(root, f"{FOLDERS[record['id'][:3]]}/{record['id']}.json", record)
    return root
