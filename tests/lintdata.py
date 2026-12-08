"""A clean ASQ data folder built by hand from the design, for the checker's tests. It calls no asqlib module: the hashes and
the folding are stated again here, so it and the checker are two readings of the design.

`records()` returns {"questions": {id: record}, ...}; `write(folder, records)` stores them as the design's paths say;
`snapshot()` is a library-catalogue/1 document; `context()` an asq-context/1 export for `hunt`; `envelope()` a
library-answer/1 document."""
import copy
import hashlib
import json
import os

from .support import tmp as _made

AS_OF = "2026-12-08"


def canon(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def sha(value):
    return hashlib.sha256(canon(value).encode("utf-8")).hexdigest()


def tmp(case):
    """A fresh folder from the suite's helper, removed by its exact path when the test ends."""
    return str(_made(case))


def fold(text):
    return " ".join(text.split()).lower()


def unchecked(ref, reason):
    return {"ref": ref, "checked": False, "catalogue": None, "item_sha256": None, "reason": reason}


def checked(ref, cat, item):
    return {"ref": ref, "checked": True, "catalogue": cat, "item_sha256": item, "reason": None}


def question(n, kind, text, asked_by, *, why="It blocks a plan.", blocks=(), priority="normal", due=None, triage=None,
             replaces=None, defaults=None, gaps=(), created="2026-01-05", checks=None, answerable_by="analyst"):
    rec = {"schema": "asq-question/1", "id": f"ASQ-{n:04d}", "kind": kind, "text": text, "asked-by": asked_by,
           "answerable-by": answerable_by, "why": why, "blocks": list(blocks), "priority": priority, "due": due,
           "triage": triage, "replaces": replaces,
           "defaults": list(defaults) if defaults is not None else [], "gap_notes": list(gaps), "created": created,
           "block_checks": [dict(c) for c in (checks if checks is not None else
                                              [unchecked(b, "an entry is not of the form <token>:<id>") for b in blocks])]}
    rec["content_hash"] = sha({k: v for k, v in rec.items() if k != "content_hash"})
    return rec


def assignment(n, q, *, to="analyst", by="A. Lead", date="2026-01-06", due="2026-06-01"):
    return {"schema": "asq-assignment/1", "id": f"ASG-{n:04d}", "question": q["id"], "question_sha256": q["content_hash"],
            "to": to, "by": by, "date": date, "due": due}


def answer(n, q, text, *, by="B. Answerer", by_model=False, date="2026-02-01", evidence=(), confidence="medium",
           defaults=(), gaps=()):
    return {"schema": "asq-answer/1", "id": f"ANS-{n:04d}", "question": q["id"], "question_sha256": q["content_hash"],
            "text": text, "by": by, "by_model": by_model, "date": date, "evidence": list(evidence),
            "confidence": confidence, "defaults": list(defaults), "gap_notes": list(gaps)}


def decision(n, a, word, *, by="C. Decider", date="2026-03-01", reason=None):
    return {"schema": "asq-decision/1", "id": f"DEC-{n:04d}", "question": a["question"], "answer": a["id"],
            "answer_sha256": sha(a), "decision": word, "by": by, "date": date, "reason": reason}


def snapshot(item_sha=None):
    return {"schema": "library-catalogue/1", "library": "hunt", "version": "0.1.0",
            "content_sha256": sha("snapshot of hunt"), "vocab": {},
            "items": [{"id": "T1003.001", "kind": "technique", "title": "LSASS", "sections": [], "status": None,
                       "sha256": item_sha or sha("item T1003.001")},
                      {"id": "T1053.005", "kind": "technique", "title": "Tasks", "sections": [], "status": None,
                       "sha256": sha("item T1053.005")}]}


def records():
    snap = snapshot()
    cat = {"library": "hunt", "version": "0.1.0", "content_sha256": snap["content_sha256"]}
    item = snap["items"][0]["sha256"]
    q1 = question(1, "PIR", "Does the renamed dumper still show in process telemetry?", "hunt", blocks=["hunt:T1003.001"],
                  priority="high", due="2026-06-30", triage="collection", checks=[checked("hunt:T1003.001", cat, item)])
    q2 = question(2, "CCIR", "Who approves containment at night?", "clear", why="The containment step waits.",
                  blocks=["clear:INC-0042"], priority="critical",
                  defaults=["blocks: not checked (no catalogue for clear)"],
                  checks=[unchecked("clear:INC-0042", "no catalogue for clear")])
    q3 = question(3, "RFI", "Which hosts run the old agent?", "hunt", blocks=["hunt:T9999"], priority="low", triage="production",
                  gaps=["names no item of the hunt catalogue"],
                  checks=[unchecked("hunt:T9999", "names no item of the hunt catalogue")])
    q4 = question(4, "FFIR", "Is the backup window long enough?", "harden", due="standing", priority="normal",
                  defaults=["priority: normal (default)"])
    q5 = question(5, "PIR", "What does the alert owner list say?", "a person", due="2026-12-31", answerable_by=None)
    q6 = question(6, "RFI", "Where is the handover note?", "assess", due="2026-01-15", created="2026-01-01")
    q7 = question(7, "PIR", "Old wording of the lateral movement question", "hunt", created="2026-01-02")
    q8 = question(9, "PIR", "New wording of the lateral movement question", "hunt", created="2026-02-02", replaces="ASQ-0007")
    q10 = question(10, "other", "A question of a kind nobody knows", "a person", why="",
                   gaps=["kind not in the known list, kept as other", "why not stated: the question names no blocker"])
    qs = [q1, q2, q3, q4, q5, q6, q7, q8, q10]
    a1 = answer(1, q1, "The dumper shows as a child of a renamed binary.", evidence=[sha("telemetry export"), "hunt:T1003.001"],
                confidence="high")
    a2 = answer(2, q2, "The duty manager approves.", date="2026-02-03")
    a3 = answer(3, q3, "Probably the three oldest servers.", by="a model", by_model=True, confidence="low",
                defaults=["confidence: low (default)"], gaps=["no evidence given"])
    a4 = answer(4, q7, "Both readings are the same.", date="2026-02-04")
    a5 = answer(5, q6, "Not known yet.", date="2026-02-05")
    d1 = decision(1, a1, "accept", date="2026-03-01")
    d2 = decision(2, a2, "accept", date="2026-04-01")
    d3 = decision(3, a2, "reject", date="2026-04-01", reason="Superseded by the new rota.")
    d4 = decision(4, a4, "accept", date="2026-03-05")
    d5 = decision(5, a1, "reject", date="2026-02-20", reason="Too early to say.")
    g1 = assignment(1, q4)
    g2 = assignment(2, q6, due=None)
    return {"questions": {r["id"]: r for r in qs}, "assignments": {r["id"]: r for r in (g1, g2)},
            "answers": {r["id"]: r for r in (a1, a2, a3, a4, a5)},
            "decisions": {r["id"]: r for r in (d1, d2, d3, d4, d5)}}


# what a person reads off the design for the clean folder, with --as-of AS_OF
EXPECTED_STATES = {"ASQ-0001": "accepted-stated", "ASQ-0002": "rejected-stated", "ASQ-0003": "answered",
                   "ASQ-0004": "assigned", "ASQ-0005": "open", "ASQ-0006": "expired", "ASQ-0007": "superseded",
                   "ASQ-0009": "open", "ASQ-0010": "open"}


def context(recs=None):
    recs = recs or records()
    a1, a3 = recs["answers"]["ANS-0001"], recs["answers"]["ANS-0003"]
    q1, q3 = recs["questions"]["ASQ-0001"], recs["questions"]["ASQ-0003"]

    def entry(q, a, status):
        return {"id": q["id"], "kind": q["kind"], "text": q["text"], "priority": q["priority"], "answer": a["text"],
                "answer_status": status, "answer_by": a["by"], "answer_date": a["date"], "confidence": a["confidence"],
                "evidence": a["evidence"], "state": EXPECTED_STATES[q["id"]], "answer_id": a["id"],
                "by_model": a["by_model"]}
    return {"schema": "asq-context/1", "library": "hunt", "version": "0.1.0", "generated": "2026-12-08",
            "questions": [entry(q1, a1, "stated"), entry(q3, a3, "suggested")]}


def envelope(command="get", data=None, notes=(), ok=True, cut=False, **extra):
    doc = {"schema": "library-answer/1", "library": "asq", "version": "0.1.0", "command": command, "ok": ok,
           "private": False, "trust": None, "data": data if data is not None else {}, "notes": list(notes), "cut": cut}
    doc.update(extra)
    return doc


def write(folder, recs):
    for sub, items in recs.items():
        os.makedirs(os.path.join(folder, sub), exist_ok=True)
        for rid, rec in items.items():
            with open(os.path.join(folder, sub, rid + ".json"), "w", encoding="utf-8") as fh:
                json.dump(rec, fh, indent=1, sort_keys=True, ensure_ascii=False)


def clean(folder):
    recs = records()
    write(folder, recs)
    return recs


def write_snapshot(path, doc=None):
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(doc or snapshot(), fh, sort_keys=True)


def mutated(recs, sub, rid, change):
    """A deep copy of the records with `change(record)` applied to one of them."""
    out = copy.deepcopy(recs)
    change(out[sub][rid])
    return out


def rehash(rec):
    """Fix a question's content_hash after an edit, so only the edit shows."""
    rec["content_hash"] = sha({k: v for k, v in rec.items() if k != "content_hash"})
    return rec
