"""A third statement of the state table, by reachability over the stored files alone (plain json and hashlib: it imports
nothing of asqlib). Order of docs/decisions.md: superseded, accepted-stated, expired, answered, rejected-stated, assigned, open."""
import hashlib
import json
from pathlib import Path

KNOWN = {
    "question": ("schema", "id", "kind", "text", "asked-by", "answerable-by", "why", "blocks", "priority", "due", "triage",
                 "replaces", "defaults", "gap_notes", "created", "block_checks"),     # the sixteen fields of the question's hash (design 1.1)
    "answer": ("schema", "id", "question", "question_sha256", "text", "by", "by_model", "date", "evidence", "confidence",
               "defaults", "gap_notes"),
}


def _hash(record, keys):
    body = {k: record[k] for k in keys if k in record}
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


def _load(root, folder):
    found = {}
    for path in sorted((Path(root) / folder).glob("*.json")) if (Path(root) / folder).is_dir() else []:
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            continue
        if isinstance(record, dict) and isinstance(record.get("id"), str):
            found.setdefault(record["id"], []).append(record)
    return {i: rs[0] for i, rs in found.items() if len(rs) == 1}      # an ID in two files is served from neither


def states(root, as_of=None):
    questions, answers = _load(root, "questions"), _load(root, "answers")
    assignments, decisions = _load(root, "assignments"), _load(root, "decisions")
    qhash = {i: _hash(q, KNOWN["question"]) for i, q in questions.items()}
    ahash = {i: _hash(a, KNOWN["answer"]) for i, a in answers.items()}
    replaced = {q["replaces"] for q in questions.values() if isinstance(q.get("replaces"), str) and q["replaces"] != q["id"]
                and q["replaces"] in questions}
    fresh = {}
    for a in answers.values():
        if a.get("question") in questions and a.get("question_sha256") == qhash[a["question"]]:
            fresh.setdefault(a["question"], []).append(a["id"])
    winner = {}
    for d in decisions.values():
        a = answers.get(d.get("answer"))
        if a is None or d.get("question") != a.get("question") or a.get("question") in replaced:
            continue
        if a["id"] not in fresh.get(a.get("question"), []) or d.get("answer_sha256") != ahash[a["id"]]:
            continue
        if d.get("decision") not in ("accept", "reject"):
            continue
        key = (d.get("date", ""), int(d["id"][4:]))
        if a["id"] not in winner or key > winner[a["id"]][0]:
            winner[a["id"]] = (key, d["decision"])
    out = {}
    for i, q in questions.items():
        mine = fresh.get(i, [])
        verdicts = [winner.get(a, (None, None))[1] for a in mine]
        due = q.get("due")
        if i in replaced:
            out[i] = "superseded"
        elif "accept" in verdicts:
            out[i] = "accepted-stated"
        elif as_of is not None and isinstance(due, str) and due != "standing" and due < as_of:
            out[i] = "expired"
        elif None in verdicts:
            out[i] = "answered"
        elif mine:
            out[i] = "rejected-stated"
        elif any(g.get("question") == i and g.get("question_sha256") == qhash[i] for g in assignments.values()):
            out[i] = "assigned"
        else:
            out[i] = "open"
    return out
