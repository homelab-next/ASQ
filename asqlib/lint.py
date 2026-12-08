"""The independent checker of an ASQ data folder.

Written from the design (docs/design.md, its invariants Q01 to Q45, docs/decisions.md) alone. It imports the standard
library only and shares no code with the library it checks: the canonical JSON, the hashes, the one-line reading of text,
the IDs and the derived states are all stated again here.

    check_folder(path, catalogues=(), as_of=None) -> (problems, notes)
    check_files({path inside the folder: text})   -> (problems, notes)   (a folder as it would be: the write guard)
    derive_states(path, as_of=None)               -> {question id: state}
    check_answer(document, path, as_of=None, catalogues=()) -> problems  (a library-answer/1 document)
    check_context(document, path, as_of=None)     -> problems     (an asq-context/1 document)
    python3 -m asqlib.lint --data DIR [--catalogue FILE]... [--as-of D] [--json]

A problem is a break of something the design says plainly. A note is a point the design leaves open, an odd thing that is
not forbidden, or a stale reference: nothing a person must fix. Each line starts with the invariant it concerns (`Q05`) or
with `FILE`, `SCHEMA`, `NOTE`.
Exit: 0 clean, 1 a problem, 3 only notes, 2 the folder cannot be read.
"""
import argparse
import datetime
import getpass
import hashlib
import json
import os
import re
import socket
import sys
import tempfile
import unicodedata

# ---- the design's words, stated again -------------------------------------------------------------------------------

KNOWN_KINDS = ("PIR", "CCIR", "FFIR", "RFI")
KINDS_STORED = KNOWN_KINDS + ("other",)
PRIORITIES = ("critical", "high", "normal", "low")
CONFIDENCES = ("low", "medium", "high")
TRIAGES = ("collection", "production")
DECISION_WORDS = ("accept", "reject")
STATES = ("superseded", "accepted-stated", "expired", "answered", "rejected-stated", "assigned", "open")
TRUST_WORDS = ("skeleton", "drafted", "reviewed", "tested")
DANGER_CLASSES = ("fetch-and-run", "obscured", "instruction", "weakens-defence", "grants-access", "wipe",
                  "command-shape")
COMPUTED_KEYS = ("state", "trust_status", "stale")
CLAIM_KEYS = ("reviewed", "tested")
TEXT_CAP = 1000
LIST_CAP = 100
BLOCKS_CAP = 20
EVIDENCE_CAP = 20
GAP_CAP = 20
FILE_BYTES = 1 << 20
SNAPSHOT_ITEMS_CAP = 20000

STATED_NOTE = "stated: this decision is a claim written in a file, not an authenticated record"
STALE_DECISION_NOTE = "stale: the decision was written against a different version of the answer"

GAP = {
    "asked_by": "asked-by not stated",
    "why": "why not stated: the question names no blocker",
    "text": "question text not stated",
    "kind": "kind not in the known list, kept as other",
}
UNKNOWN_KIND_NOTE = GAP["kind"]
PRIORITY_ROW = "priority: normal (default)"

# kind, folder, id prefix, schema, the invariant for its ids
KINDS = (("question", "questions", "ASQ", "asq-question/1", "Q01"),
         ("assignment", "assignments", "ASG", "asq-assignment/1", "Q02"),
         ("answer", "answers", "ANS", "asq-answer/1", "Q03"),
         ("decision", "decisions", "DEC", "asq-decision/1", "Q04"))

# the keys each schema defines: a record's hash is taken over these only
# the sixteen fields a question's hash is taken over (design 1.1); `content_hash` holds the hash and is not one of them
Q_HASHED = ("schema", "id", "kind", "text", "asked-by", "answerable-by", "why", "blocks", "priority", "due", "triage",
            "replaces", "defaults", "gap_notes", "created", "block_checks")
Q_KEYS = Q_HASHED + ("content_hash",)
G_KEYS = ("schema", "id", "question", "question_sha256", "to", "by", "date", "due", "defaults", "gap_notes")
A_KEYS = ("schema", "id", "question", "question_sha256", "text", "by", "by_model", "date", "evidence", "confidence",
          "defaults", "gap_notes")
D_KEYS = ("schema", "id", "question", "answer", "answer_sha256", "decision", "by", "date", "reason", "defaults",
          "gap_notes")
CONTEXT_ENTRY = ("id", "kind", "text", "priority", "answer", "answer_status", "answer_by", "answer_date", "confidence",
                 "evidence", "state", "answer_id", "by_model")

HEX64 = re.compile(r"[0-9a-f]{64}\Z")
DATE = re.compile(r"\d{4}-\d{2}-\d{2}\Z")
TOKEN = re.compile(r"[a-z][a-z0-9]{1,15}\Z")
PLAIN_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,99}\Z")
ANY_ID = re.compile(r"(ASQ|ASG|ANS|DEC)-\d{4,}\Z")


class FolderUnreadable(Exception):
    """The data folder itself cannot be read (exit 2)."""


# ---- canonical JSON, hashes, the one-line reading -------------------------------------------------------------------

def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def sha(value):
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()


def fold_line(text, cap=TEXT_CAP):
    """NFKC; format characters out; white space (tab and newline included) folded to one space; other control characters
    and lone surrogates out; stripped; cut at the cap."""
    t = unicodedata.normalize("NFKC", text)
    t = "".join(c for c in t if unicodedata.category(c) != "Cf")
    t = " ".join(t.split())
    t = "".join(c for c in t if unicodedata.category(c) not in ("Cc", "Cs"))
    t = " ".join(t.split())
    return t[:cap]


def tok(text):
    """The key a token or a text is compared by: the one-line reading, case folded."""
    return fold_line(text).casefold() if isinstance(text, str) else ""


def _hidden(text):
    return any(unicodedata.category(c) in ("Cc", "Cf", "Cs") for c in text)


def _isint(x):
    return isinstance(x, int) and not isinstance(x, bool)


def _isstr(x):
    return isinstance(x, str)


def _date(x):
    if not (_isstr(x) and DATE.match(x)):
        return False
    try:
        datetime.date.fromisoformat(x)
    except ValueError:
        return False
    return True


def _number(rid):
    m = re.search(r"(\d+)\Z", rid) if _isstr(rid) else None
    return int(m.group(1)) if m else -1


def _hex(x):
    return _isstr(x) and bool(HEX64.match(x))


def _check_as_of(as_of):
    if as_of is not None and not _date(as_of):
        raise ValueError("as_of is not a date YYYY-MM-DD")
    return as_of


# ---- reading the folder ---------------------------------------------------------------------------------------------

class _Report:
    def __init__(self):
        self.problems = set()
        self.notes = set()

    def hard(self, code, where, message):
        self.problems.add(f"{code} {where}: {message}")

    def soft(self, where, message, code="NOTE"):
        self.notes.add(f"{code} {where}: {message}")


def _no_float(text):
    raise ValueError("a floating-point number (canonical JSON has no float)")


def _no_constant(text):
    raise ValueError("NaN or Infinity (not JSON)")


def _pairs(pairs):
    seen = {}
    for key, value in pairs:
        if key in seen:
            raise ValueError("a key twice: " + fold_line(str(key))[:40])
        seen[key] = value
    return seen


def _loads(text):
    return json.loads(text, object_pairs_hook=_pairs, parse_float=_no_float, parse_constant=_no_constant)


class _Folder:
    """The records of a data folder, read as data. `recs[kind]` maps an ID to (file, record)."""

    def __init__(self, path, rep=None, view=None):
        """`view`, when given, is the folder as a dict {`questions/ASQ-0001.json`: the text of the file}: nothing is read
        from the disk then, and `path` only names the folder in what is said."""
        self.path = path
        self.rep = rep or _Report()
        self.view = view
        self.recs = {k[0]: {} for k in KINDS}
        self.files = {k[0]: [] for k in KINDS}
        if view is None:
            try:
                if not os.path.isdir(path):
                    raise FolderUnreadable("not a folder")
                os.listdir(path)
            except OSError as e:
                raise FolderUnreadable(e.__class__.__name__)
        found = False
        for kind, sub, prefix, schema, code in KINDS:
            base = os.path.join(path, sub)
            if view is not None:
                names = sorted(k[len(sub) + 1:] for k in view if k.startswith(sub + "/"))
                found = found or bool(names)
            else:
                if os.path.islink(base) or (os.path.exists(base) and not os.path.isdir(base)):
                    self.rep.hard("FILE", sub, "not a folder of records")
                    continue
                if not os.path.isdir(base):
                    continue
                found = True
                try:
                    names = sorted(os.listdir(base))
                except OSError:
                    raise FolderUnreadable(sub)
            for name in names:
                self._file(kind, sub, prefix, schema, code, base, name)
        if not found:
            self.rep.soft(".", "no record folder (questions, assignments, answers, decisions) is there")
        for kind in self.recs:
            for file, rid, rec in self.files[kind]:
                key = rec.get("id") if _isstr(rec.get("id")) else rid
                if key in self.recs[kind]:
                    first = self.recs[kind][key][0]
                    self.rep.hard(_code(kind), file, f"duplicate id: {key} appears in two files ({first})")
                else:
                    self.recs[kind][key] = (file, rec)

    def _file(self, kind, sub, prefix, schema, code, base, name):
        file = f"{sub}/{name}"
        full = os.path.join(base, name)
        if not re.match(rf"{prefix}-\d{{4,}}[^/]*\.json\Z", name):      # a second file of one ID has another name (1.8)
            self.rep.soft(file, "a file that is not a record name of this folder, not read")
            return
        if self.view is None and (os.path.islink(full) or not os.path.isfile(full)):
            self.rep.hard("FILE", file, "not a regular file")
            return
        try:
            if self.view is not None:
                text = self.view[file]
                if len(text.encode("utf-8")) > FILE_BYTES:
                    self.rep.hard("FILE", file, "larger than 1 MiB")
                    return
            else:
                if os.path.getsize(full) > FILE_BYTES:
                    self.rep.hard("FILE", file, "larger than 1 MiB")
                    return
                with open(full, "rb") as fh:
                    text = fh.read().decode("utf-8")
            if text.startswith("﻿"):
                text = text[1:]
            rec = _loads(text)
        except (OSError, ValueError, RecursionError) as e:
            self.rep.hard("FILE", file, "unreadable: " + fold_line(e.__class__.__name__ + " " + str(e))[:120])
            return
        if not isinstance(rec, dict):
            self.rep.hard("FILE", file, "not a JSON object")
            return
        self.files[kind].append((file, name[:-5], rec))
        if rec.get("schema") != schema:
            self.rep.hard("SCHEMA", file, f"schema is not {schema}")
        rid = rec.get("id")
        if rid != name[:-5]:
            self.rep.hard(code, file, "id does not match the file name")
        elif not re.match(rf"{prefix}-\d{{4,}}\Z", str(rid)) or not PLAIN_ID.match(rid):
            self.rep.hard(code, file, "id has the wrong shape")

    def ids(self, kind):
        return sorted(self.recs[kind], key=lambda i: (_number(i), i))

    def get(self, kind, rid):
        hit = self.recs[kind].get(rid) if _isstr(rid) else None
        return hit[1] if hit else None


def _code(kind):
    return {"question": "Q01", "assignment": "Q02", "answer": "Q03", "decision": "Q04"}[kind]


# ---- hashes of records ----------------------------------------------------------------------------------------------

def _defined(rec, keys):
    return {k: v for k, v in rec.items() if k in keys}


def _safe_sha(value):
    try:
        return sha(value)
    except (ValueError, TypeError, RecursionError):
        return None


def _content_hash(q):
    """The question's hash (design 1.1): over the sixteen fields of Q_HASHED. None when the record cannot be hashed."""
    return _safe_sha({k: v for k, v in q.items() if k in Q_HASHED})


def _question_hashes(q):
    """What a record may call the question's current hash: the one value the sixteen fields hash to."""
    h = _content_hash(q)
    return {h} if h else set()


def _answer_hashes(a):
    h = _safe_sha(_defined(a, A_KEYS))
    return {h} if h else set()


# ---- derived states (design 5.1) ------------------------------------------------------------------------------------

def _replaced(fold):
    out = set()
    for qid in fold.ids("question"):
        target = fold.get("question", qid).get("replaces")
        if _isstr(target) and target != qid and target in fold.recs["question"]:
            out.add(target)
    return out


def _decision_key(fold, did):
    d = fold.get("decision", did)
    return (d["date"] if _date(d.get("date")) else "", _number(did))


def _current_answers(fold, qid):
    q = fold.get("question", qid)
    hashes = _question_hashes(q)
    return [aid for aid in fold.ids("answer")
            if fold.get("answer", aid).get("question") == qid and fold.get("answer", aid).get("question_sha256") in hashes]


def _live_decisions(fold, aid):
    hashes = _answer_hashes(fold.get("answer", aid))
    return [did for did in fold.ids("decision")
            if fold.get("decision", did).get("answer") == aid and fold.get("decision", did).get("decision") in DECISION_WORDS
            and fold.get("decision", did).get("answer_sha256") in hashes]


def _winner(fold, aid):
    """The winning decision of an answer: non-stale, later date, then higher DEC number. None when there is none."""
    live = _live_decisions(fold, aid)
    if not live:
        return None
    return max(live, key=lambda d: _decision_key(fold, d))


def _states(fold, as_of=None):
    replaced = _replaced(fold)
    assigned = {fold.get("assignment", g).get("question") for g in fold.ids("assignment")}
    out = {}
    for qid in fold.ids("question"):
        q = fold.get("question", qid)
        answers = _current_answers(fold, qid)
        wins = {aid: _winner(fold, aid) for aid in answers}
        verdicts = {aid: (fold.get("decision", w)["decision"] if w else None) for aid, w in wins.items()}
        due = q.get("due")
        if qid in replaced:
            out[qid] = "superseded"
        elif "accept" in verdicts.values():
            out[qid] = "accepted-stated"
        elif as_of and _date(due) and due < as_of:
            out[qid] = "expired"
        elif None in verdicts.values():
            out[qid] = "answered"
        elif verdicts and all(v == "reject" for v in verdicts.values()):
            out[qid] = "rejected-stated"
        elif qid in assigned:
            out[qid] = "assigned"
        else:
            out[qid] = "open"
    return out


def derive_states(path, as_of=None):
    """{question id: state} for every question, derived from the records alone, in the order of docs/decisions.md.
    Without `as_of` no question is expired. A folder that cannot be read raises FolderUnreadable."""
    _check_as_of(as_of)
    return _states(_Folder(path), as_of)


# ---- generic checks over a record -----------------------------------------------------------------------------------

def _walk(value, path=""):
    if isinstance(value, dict):
        for k, v in value.items():
            yield from _walk(v, f"{path}.{k}" if path else str(k))
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from _walk(v, f"{path}[{i}]")
    else:
        yield path, value


def _keys(value):
    if isinstance(value, dict):
        for k, v in value.items():
            yield k
            yield from _keys(v)
    elif isinstance(value, list):
        for v in value:
            yield from _keys(v)


def _generic(rep, file, rec):
    for key in _keys(rec):
        if key in COMPUTED_KEYS:
            rep.hard("Q07", file, f"holds a computed field `{key}`")
        if key in CLAIM_KEYS:
            rep.hard("Q12", file, f"holds `{key}`: no data file can claim that status")
    for path, value in _walk(rec):
        if _isstr(value):
            if _hidden(value):
                rep.hard("Q34", file, f"{path} holds a control or format character")
            elif fold_line(value, 10 ** 9) != value:
                rep.soft(file, f"{path} is not one folded line (design 8.1)", "Q17")
            if len(value) > TEXT_CAP:
                rep.hard("Q16", file, f"{path} is longer than {TEXT_CAP} characters")
            if "[withheld:" in value.casefold():
                rep.soft(file, f"{path} imitates a withheld placeholder: it will be withheld as obscured", "Q18")
        elif isinstance(value, float):
            rep.hard("Q39", file, f"{path} is a floating-point number")


def _shape(rep, file, rec, required, soft_missing=None, known=()):
    soft_missing = soft_missing or {}
    """required: field -> predicate. A missing field or a wrong type is a problem. `soft_missing`: field -> predicate, a
    missing field is a note. An unknown key is a note."""
    for field, ok in required.items():
        if field not in rec:
            rep.hard("SCHEMA", file, f"missing key `{field}`")
        elif not ok(rec[field]):
            rep.hard("SCHEMA", file, f"`{field}` has the wrong type or shape")
    for field, ok in soft_missing.items():
        if field not in rec:
            rep.soft(file, f"lacks `{field}`: read as empty or null (design 1)", "SCHEMA")
        elif not ok(rec[field]):
            rep.hard("SCHEMA", file, f"`{field}` has the wrong type or shape")
    for key in rec:
        if key not in required and key not in soft_missing and key not in known and key not in COMPUTED_KEYS \
                and key not in CLAIM_KEYS:
            rep.soft(file, f"unknown key `{key}` (changes no hash, no state)")


def _liststr(x, cap=LIST_CAP):
    return isinstance(x, list) and len(x) <= cap and all(_isstr(i) for i in x)


def _textnull(x):
    return x is None or _isstr(x)


def _due(x):
    return x is None or x == "standing" or _date(x)


# ---- questions ------------------------------------------------------------------------------------------------------

def _block_token(entry):
    if ":" not in entry:
        return None, entry
    t, i = entry.split(":", 1)
    return t, i


def _checks_ok(x):
    """block_checks: a list of rows {ref, checked, catalogue, item_sha256, reason} (design 2.7)."""
    if not isinstance(x, list) or len(x) > BLOCKS_CAP:
        return False
    for r in x:
        if not (isinstance(r, dict) and set(r) == {"ref", "checked", "catalogue", "item_sha256", "reason"}
                and _isstr(r["ref"]) and isinstance(r["checked"], bool) and _catalogue_ok(r["catalogue"])
                and (r["item_sha256"] is None or _hex(r["item_sha256"])) and _textnull(r["reason"])):
            return False
    return True


def _catalogue_ok(x):
    return x is None or (isinstance(x, dict) and set(x) == {"library", "version", "content_sha256"}
                         and _isstr(x["library"]) and _isstr(x["version"]) and _hex(x["content_sha256"]))


def _snapshots(catalogues, rep):
    out = {}
    for n, c in enumerate(catalogues, 1):
        label = f"catalogue {n}"
        doc = c
        if not isinstance(c, dict):
            try:
                with open(c, "rb") as fh:
                    raw = fh.read(FILE_BYTES + 1)
                if len(raw) > FILE_BYTES:
                    raise ValueError
                doc = _loads(raw.decode("utf-8"))
            except (OSError, ValueError, TypeError, RecursionError):
                rep.soft(label, "a snapshot that is not readable: counted as not supplied")
                continue
        if (not isinstance(doc, dict) or doc.get("schema") != "library-catalogue/1" or not _isstr(doc.get("library"))
                or not TOKEN.match(doc["library"]) or not isinstance(doc.get("items"), list)):
            rep.soft(label, "a snapshot that is not a library-catalogue/1 document: counted as not supplied")
            continue
        items = {}
        for it in doc["items"][:SNAPSHOT_ITEMS_CAP]:
            if isinstance(it, dict) and _isstr(it.get("id")):
                items[it["id"]] = it.get("sha256")
        if len(doc["items"]) > SNAPSHOT_ITEMS_CAP:
            rep.soft(label, "a snapshot longer than 20,000 items was cut")
        out.setdefault(doc["library"], {"version": doc.get("version"), "content_sha256": doc.get("content_sha256"),
                                        "items": items})
    return out


def _check_questions(fold, rep, snaps):
    seen = {}
    replaced = _replaced(fold)
    checked_without_snapshot = 0
    for qid in fold.ids("question"):
        file, q = fold.recs["question"][qid]
        _generic(rep, file, q)
        _shape(rep, file, q, {
            "schema": _isstr, "id": _isstr, "kind": _isstr, "text": _textnull, "asked-by": _textnull,
            "answerable-by": _textnull, "why": _textnull,
            "blocks": lambda x: isinstance(x, list) and all(_isstr(i) for i in x), "priority": _isstr, "due": _due,
            "replaces": _textnull, "created": _date, "content_hash": _hex},
            {"defaults": lambda x: _liststr(x), "gap_notes": lambda x: _liststr(x, 10 ** 6),
             "triage": _textnull, "block_checks": _checks_ok})
        _question_values(rep, file, q)
        if _hex(q.get("content_hash")) and q["content_hash"] != _content_hash(q):
            rep.hard("Q05", file, "content_hash does not recompute from the sixteen fields of the design")
        # Q06 duplicates by (kind, folded text, sorted blocks)
        if _isstr(q.get("kind")) and _isstr(q.get("text")) and isinstance(q.get("blocks"), list) \
                and all(_isstr(b) for b in q["blocks"]):
            key = (q["kind"], tok(q["text"]), tuple(sorted(q["blocks"])))
            if key in seen:
                rep.hard("Q06", file, f"duplicate of {seen[key]}: same kind, folded text and blocks")
            else:
                seen[key] = qid
        _question_gaps(rep, file, q)
        _question_blocks(rep, file, q, snaps)
        for row in q.get("block_checks") if _checks_ok(q.get("block_checks")) else []:
            if row["checked"] and row["catalogue"] is not None and row["catalogue"]["library"] not in snaps:
                checked_without_snapshot += 1
                break
        target = q.get("replaces")
        if _isstr(target):
            if target == qid:
                rep.hard("Q36", file, "replaces itself")
            elif not ANY_ID.match(target) or not target.startswith("ASQ-"):
                rep.hard("Q36", file, "replaces something that is not an ASQ id")
            elif target not in fold.recs["question"]:
                rep.hard("Q36", file, f"replaces {target}, which is not a stored question")
    for qid in fold.ids("question"):    # a cycle of replaces
        seen_ids, cur = set(), qid
        while True:
            nxt = fold.get("question", cur).get("replaces")
            if not _isstr(nxt) or nxt not in fold.recs["question"] or nxt == cur:
                break
            if nxt in seen_ids or nxt == qid:
                rep.hard("Q36", fold.recs["question"][qid][0], "replaces makes a cycle")
                break
            seen_ids.add(nxt)
            cur = nxt
    by_target = {}
    for qid in fold.ids("question"):
        t = fold.get("question", qid).get("replaces")
        if _isstr(t) and t != qid:
            by_target.setdefault(t, []).append(qid)
    for t, who in by_target.items():
        if len(who) > 1:
            rep.soft("questions", f"{', '.join(who)} all replace {t}", "Q36")
    if checked_without_snapshot:
        rep.soft("questions", f"{checked_without_snapshot} checked question(s) with no snapshot supplied for their "
                              "library: staleness is not known", "Q42")


def _question_values(rep, file, q):
    kind = q.get("kind")
    if _isstr(kind):
        if kind not in KINDS_STORED:
            if kind.casefold() in [k.casefold() for k in KINDS_STORED]:
                rep.soft(file, "kind is not in the canonical case", "Q01")
            else:
                # decisions.md: an unknown kind is kept as `other` with a note, never refused
                rep.soft(file, "kind is not PIR, CCIR, FFIR, RFI or other: kept as read", "Q01")
    if _isstr(q.get("priority")) and q["priority"] not in PRIORITIES:
        rep.soft(file, "priority is not critical, high, normal or low", "Q01")
    if _isstr(q.get("triage")) and q["triage"] not in TRIAGES:
        rep.soft(file, "triage is not collection or production", "Q01")
    if _isstr(q.get("due")) and q["due"] != "standing" and not _date(q["due"]):
        pass    # the shape check already reported it
    if isinstance(q.get("blocks"), list):
        if len(q["blocks"]) > BLOCKS_CAP:
            rep.hard("Q29", file, f"`blocks` holds more than {BLOCKS_CAP} entries")
        if len(set(q["blocks"])) != len(q["blocks"]):
            rep.soft(file, "a block listed twice", "Q06")
        for b in q["blocks"]:
            if _isstr(b) and (":" not in b or not b.split(":", 1)[0] or not b.split(":", 1)[1]):
                rep.soft(file, "a block that is not of the form <token>:<id>", "Q40")
    for f in ("gap_notes", "defaults"):
        v = q.get(f)
        if isinstance(v, list):
            cap = GAP_CAP if f == "gap_notes" else LIST_CAP
            if len(v) > cap:
                rep.hard("Q29" if f == "gap_notes" else "Q16", file, f"`{f}` holds more than {cap} entries")


def _question_gaps(rep, file, q):
    notes = q.get("gap_notes") if _liststr(q.get("gap_notes"), 10 ** 6) else []
    full = len(notes) >= GAP_CAP
    named = set(notes)

    def expect(cond, text):
        if cond and text not in named and not full:
            rep.soft(file, f"expected the gap note: {text}", "Q31")
        if not cond and text in named:
            rep.soft(file, f"gap note says something the record does not show: {text}", "Q31")

    empty = lambda v: v is None or (_isstr(v) and not v.strip())
    if all(k in q for k in ("asked-by", "why", "text", "kind")):
        expect(empty(q["asked-by"]), GAP["asked_by"])
        expect(empty(q["why"]), GAP["why"])
        expect(empty(q["text"]), GAP["text"])
        expect(q["kind"] == "other", UNKNOWN_KIND_NOTE)
    defaults = q.get("defaults") if _liststr(q.get("defaults"), 10 ** 6) else []
    for row in defaults:
        m = re.match(r"priority: (\S+) \(default\)\Z", row)
        if m:
            if q.get("priority") != m.group(1):
                rep.hard("Q31", file, f"default row `{row}` is not the stored priority")
        elif re.match(r"blocks: not checked \(no catalogue for [^()\s]+\)\Z", row):
            pass
        else:
            rep.soft(file, "a defaults row in a wording the design does not give", "Q31")
    if len([r for r in defaults if r.startswith("priority:")]) > 1:
        rep.soft(file, "two default rows for priority", "Q31")


def _question_blocks(rep, file, q, snaps):
    """block_checks (design 2.7): one row for each `blocks` entry, in order; a checked row proves itself, an unchecked row
    says why."""
    blocks = q.get("blocks") if isinstance(q.get("blocks"), list) else []
    blocks = [b for b in blocks if _isstr(b)]
    rows = q.get("block_checks")
    notes = q.get("gap_notes") if _liststr(q.get("gap_notes"), 10 ** 6) else []
    defaults = q.get("defaults") if _liststr(q.get("defaults"), 10 ** 6) else []
    if rows is None or not _checks_ok(rows):
        return      # missing is a note and a wrong shape a problem: the shape check has said so
    if len(rows) != len(blocks):
        if blocks or rows:
            rep.hard("Q40", file, "block_checks does not hold one row for each `blocks` entry")
        return
    for n, (row, entry) in enumerate(zip(rows, blocks), 1):
        where = f"block_checks row {n}"
        if row["ref"] != entry:
            rep.hard("Q40", file, f"{where}: ref is not the {n}th `blocks` entry")
        token = _block_token(entry)[0]
        if row["checked"]:
            if row["catalogue"] is None or row["item_sha256"] is None:
                rep.hard("Q40", file, f"{where}: checked, but no catalogue object or no item_sha256")
                continue
            if row["reason"] is not None:
                rep.hard("Q40", file, f"{where}: checked, but it holds a reason")
            if tok(row["catalogue"]["library"]) != tok(token):
                rep.hard("Q40", file, f"{where}: checked against a catalogue of another library than the entry names")
                continue
            snap = snaps.get(row["catalogue"]["library"])
            if snap:
                _stale_block(rep, file, row, snap)
        else:
            if row["catalogue"] is not None or row["item_sha256"] is not None:
                rep.hard("Q41", file, f"{where}: unchecked, but it holds a catalogue or an item_sha256")
            if not _isstr(row["reason"]) or not row["reason"].strip():
                rep.hard("Q41", file, f"{where}: unchecked, and no reason says why")
            elif token is None:
                if row["reason"] != "an entry is not of the form <token>:<id>":
                    rep.soft(file, f"{where}: a reason in a wording the design does not give", "Q41")
                if "blocks: not checked (an entry is not of the form <token>:<id>)" not in defaults:
                    rep.hard("Q31", file, f"{where}: not a reference and the defaults list does not say so")
            elif row["reason"] == f"no catalogue for {token}":
                if f"blocks: not checked (no catalogue for {token})" not in defaults:
                    rep.hard("Q31", file, f"blocks of {token} unchecked and the defaults list does not say so")
            elif re.match(rf"names (no item|\d+ items) of the {re.escape(token)} catalogue(: a person must choose)?\Z",
                          row["reason"]):
                if row["reason"] not in notes and len(notes) < GAP_CAP:
                    rep.soft(file, f"{where}: the reason is not among the gap notes", "Q41")
            else:
                rep.soft(file, f"{where}: a reason in a wording the design does not give", "Q41")
    tokens = {_block_token(b)[0] for b in blocks if _block_token(b)[0]}
    for row in defaults:
        m = re.match(r"blocks: not checked \(no catalogue for ([^()\s]+)\)\Z", row)
        if m and m.group(1) not in tokens:
            rep.soft(file, f"default row names {m.group(1)}, which no block names", "Q31")
    for n in notes:
        m = re.match(r"names (no item|\d+ items) of the ([^\s]+) catalogue", n)
        if m and m.group(2) not in tokens:
            rep.soft(file, f"gap note names the {m.group(2)} catalogue, which no block names", "Q41")


def _stale_block(rep, file, row, snap):
    cat, item_sha = row["catalogue"], row["item_sha256"]
    same = cat.get("content_sha256") == snap["content_sha256"]
    ids = [i for i in _pieces(_block_token(row["ref"])[1]) if i in snap["items"]]
    if not ids:
        if same:
            rep.hard("Q40", file, "a checked reference names no item of the snapshot it was checked against")
        else:
            rep.soft(file, f"stale: the item is no longer in the {cat['library']} catalogue", "Q42")
        return
    if len(ids) > 1:
        rep.soft(file, "stale: the reference now names more than one item of the catalogue", "Q42")
        return
    if snap["items"][ids[0]] != item_sha:
        if same:
            rep.hard("Q40", file, "item_sha256 is not the item's sha256 in the snapshot it names")
        else:
            rep.soft(file, "stale: the item has changed since this question was checked", "Q42")
    elif not same or cat.get("version") != snap["version"]:
        rep.soft(file, "the snapshot supplied is another one than the question was checked against", "Q42")


def _pieces(entry_id):
    """The distinct candidate item IDs of the part of an entry after the first colon (design 2.7)."""
    out = []
    for piece in re.split(r"[^A-Za-z0-9._:@-]+", entry_id):
        if piece.endswith("."):
            piece = piece[:-1]
        if piece and piece not in out:
            out.append(piece)
    return out


# ---- assignments, answers, decisions --------------------------------------------------------------------------------

def _check_assignments(fold, rep):
    for gid in fold.ids("assignment"):
        file, g = fold.recs["assignment"][gid]
        _generic(rep, file, g)
        _shape(rep, file, g, {"schema": _isstr, "id": _isstr, "question": _isstr, "question_sha256": _hex,
                              "to": lambda x: _isstr(x) and bool(x.strip()), "by": lambda x: _isstr(x) and bool(x.strip()),
                              "date": _date, "due": lambda x: x is None or _date(x)}, known=("defaults", "gap_notes"))
        _question_ref(fold, rep, file, g, "question", "question_sha256")


def _question_ref(fold, rep, file, rec, qkey, hkey):
    qid = rec.get(qkey)
    q = fold.get("question", qid)
    if q is None:
        rep.hard("Q32", file, f"names {qid if _isstr(qid) else 'no question'}, which is not a stored question")
        return None
    if _hex(rec.get(hkey)) and rec[hkey] not in _question_hashes(q):
        rep.soft(file, "stale: the record was written against a different version of the question", "Q43")
    return q


def _evidence_problem(e):
    """Why an evidence entry is not a hash or a locator, or None."""
    if _hex(e):
        return None
    if "://" in e or e.casefold().startswith(("www.", "file:", "mailto:")):
        return "a URL"
    if "/" in e or e.startswith("~") or re.match(r"[A-Za-z]:[\\/]", e) or "\\" in e:
        return "a file path"
    if re.search(r"(?<![0-9.])[0-9]{1,3}(\.[0-9]{1,3}){3}(?![0-9.])", e):
        return "a host address"
    if re.match(r"[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}(:\d+)?(/|\Z)", e):
        return "a host name"
    return None


def _check_answers(fold, rep):
    for aid in fold.ids("answer"):
        file, a = fold.recs["answer"][aid]
        _generic(rep, file, a)
        _shape(rep, file, a, {"schema": _isstr, "id": _isstr, "question": _isstr, "question_sha256": _hex,
                              "text": _isstr, "by": lambda x: _isstr(x) and bool(x.strip()),
                              "by_model": lambda x: isinstance(x, bool), "date": _date, "confidence": _isstr,
                              "evidence": lambda x: isinstance(x, list) and all(_isstr(i) for i in x)},
               {"defaults": lambda x: _liststr(x), "gap_notes": lambda x: _liststr(x, 10 ** 6)})
        _question_ref(fold, rep, file, a, "question", "question_sha256")
        if _isstr(a.get("text")) and not a["text"].strip():
            rep.soft(file, "an answer with no text", "Q16")
        if _isstr(a.get("confidence")) and a["confidence"] not in CONFIDENCES:
            rep.soft(file, "confidence is not low, medium or high", "Q01")
        ev = a.get("evidence")
        if isinstance(ev, list):
            if len(ev) > EVIDENCE_CAP:
                rep.hard("Q16", file, f"`evidence` holds more than {EVIDENCE_CAP} entries")
            for e in ev:
                if _isstr(e):
                    why = _evidence_problem(e)
                    if why:
                        rep.hard("Q35", file, f"an evidence entry is {why}: hashes and locators only")
                    elif re.match(r"[0-9A-Fa-f]{64}\Z", e) and not _hex(e):
                        rep.soft(file, "an evidence entry that looks like a hash in upper case", "Q35")
        if isinstance(a.get("gap_notes"), list) and len(a["gap_notes"]) > GAP_CAP:
            rep.hard("Q29", file, f"`gap_notes` holds more than {GAP_CAP} entries")
        for row in a.get("defaults") if _liststr(a.get("defaults"), 10 ** 6) else []:
            m = re.match(r"confidence: (\S+) \(default( for a model's answer)?\)\Z", row)
            if m:
                if a.get("confidence") != m.group(1):
                    rep.hard("Q31", file, f"default row `{row}` is not the stored confidence")
                elif m.group(2) and (a.get("by_model") is not True or m.group(1) != "low"):
                    rep.soft(file, "the model's-answer default row on an answer that is not a model's, or not low", "Q31")
            else:
                rep.soft(file, "a defaults row in a wording the design does not give", "Q31")


def _check_decisions(fold, rep):
    for did in fold.ids("decision"):
        file, d = fold.recs["decision"][did]
        _generic(rep, file, d)
        _shape(rep, file, d, {"schema": _isstr, "id": _isstr, "question": _isstr, "answer": _isstr,
                              "answer_sha256": _hex, "decision": lambda x: _isstr(x) and x in DECISION_WORDS,
                              "by": lambda x: _isstr(x) and bool(x.strip()), "date": _date, "reason": _textnull},
               known=("defaults", "gap_notes"))
        a = fold.get("answer", d.get("answer"))
        if a is None:
            rep.hard("Q33", file, f"names {d.get('answer') if _isstr(d.get('answer')) else 'no answer'}, "
                                  "which is not a stored answer")
        else:
            if d.get("question") != a.get("question"):
                rep.soft(file, "names another question than its answer does", "Q33")
            if d.get("answer_sha256") not in _answer_hashes(a):
                rep.soft(file, STALE_DECISION_NOTE, "Q09")
            q = fold.get("question", a.get("question"))
            if q is not None:
                if a.get("question_sha256") not in _question_hashes(q):
                    rep.soft(file, "the decision is on an answer that is stale: it counts for nothing", "Q43")
        if _isstr(d.get("question")) and fold.get("question", d["question"]) is None:
            rep.hard("Q33", file, f"names {d['question']}, which is not a stored question")
        if d.get("decision") == "reject" and not (_isstr(d.get("reason")) and d["reason"].strip()):
            rep.hard("Q11", file, "a rejection without a reason")


def check_files(files, catalogues=(), as_of=None):
    """The same as check_folder over a folder that is not on the disk: `files` maps a path inside the data folder
    (`questions/ASQ-0001.json`) to the text of that file. Returns (problems, notes)."""
    return check_folder("", catalogues, as_of, view=files)


def check_folder(path, catalogues=(), as_of=None, view=None):
    """Check a data folder: returns (problems, notes), each a sorted list of one-line texts. `catalogues` are
    library-catalogue/1 files (or parsed documents); with them a checked question is compared with its item. A folder that
    cannot be read raises FolderUnreadable."""
    rep = _Report()
    fold = _Folder(path, rep, view)
    if as_of is not None and not _date(as_of):
        rep.hard("Q21", "as_of", "not a date YYYY-MM-DD")
    snaps = _snapshots(list(catalogues), rep)
    _check_questions(fold, rep, snaps)
    _check_assignments(fold, rep)
    _check_answers(fold, rep)
    _check_decisions(fold, rep)
    return sorted(rep.problems), sorted(rep.notes)


# ---- the checks over a command's output ----------------------------------------------------------------------------

_CLOCK = re.compile(r"\b\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}|\b\d{1,2}:\d{2}:\d{2}\b")
_MACHINE_PATH = re.compile(r"(^|[\s\"'(=])(/home/|/Users/|/tmp/|/root/|/dev/shm/|[A-Za-z]:\\Users\\)")      # this machine's places; a path a record's text mentions is data
_ERROR_CODES = ("unknown-id", "unknown-section", "unknown-platform", "bad-input", "unknown-argument", "rejected",
                "incomplete", "not-built", "too-large", "rate-limited", "internal")
_WRITING = ("ask", "collect", "assign", "answer", "accept", "reject")
_PERSON_ARGS = ("by", "name", "person", "asked-by", "asked_by", "author", "user")


def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from _strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from _strings(v)


def _dicts(value):
    if isinstance(value, dict):
        yield value
        for v in value.values():
            yield from _dicts(v)
    elif isinstance(value, list):
        for v in value:
            yield from _dicts(v)


def _dicts_ctx(value, ctx=()):
    """Every dict under value with the dicts that hold it (outermost first): a label may sit on the table around a record."""
    if isinstance(value, dict):
        yield value, ctx
        for v in value.values():
            yield from _dicts_ctx(v, ctx + (value,))
    elif isinstance(value, list):
        for v in value:
            yield from _dicts_ctx(v, ctx)


def _parse(document):
    if isinstance(document, (str, bytes)):
        try:
            return json.loads(document, object_pairs_hook=_pairs, parse_constant=_no_constant)
        except (ValueError, RecursionError) as e:
            return "the document is not JSON: " + fold_line(str(e))[:80]
    return document


def _machine_names(path):
    names = set()
    try:
        names = {x for x in (getpass.getuser(), socket.gethostname()) if len(x) >= 4}
    except (OSError, KeyError, ImportError):
        pass
    where = [os.path.abspath(path), str(path), os.path.dirname(os.path.abspath(path)), os.getcwd(),
             os.path.expanduser("~"), tempfile.gettempdir()]
    return names, where


def _scan_texts(add, texts, notes, path):
    names, where = _machine_names(path)
    for t in texts:
        if _hidden(t.replace("\n", " ").replace("\t", " ")):
            add("Q34 a text holds a control or format character")
        if "Traceback (most recent call last)" in t:
            add("Q19 a traceback is in the output")
        if any(len(w) > 1 and w in t for w in where) or _MACHINE_PATH.search(t):
            add("Q35 a text names a path")
        if _CLOCK.search(t):
            add("Q35 a text names a clock time")
        for n in names:
            if re.search(rf"(?<![\w-]){re.escape(n)}(?![\w-])", t, re.I):
                add("Q35 a text names the user or the host")
        for m in re.finditer(r"\[withheld: ([^\]]*)\]", t):
            if m.group(1) not in DANGER_CLASSES:
                add("Q18 a withheld placeholder names no class of the design")
    if notes is not None and any("[withheld:" in t for t in texts if t not in notes) \
            and not any("withheld" in n for n in notes):
        add("Q18 text was withheld but the notes do not say which field")


def check_answer(document, path, as_of=None, catalogues=()):
    """Problems in one `library-answer/1` document (a parsed object or its JSON text) against the folder it was made from.
    `catalogues` are the snapshots the command was given: with one for a question's library its staleness is known. A folder
    that cannot be read raises FolderUnreadable."""
    _check_as_of(as_of)
    document = _parse(document)
    if isinstance(document, str):
        return ["Q27 " + document]
    if not isinstance(document, dict):
        return ["Q27 the output is not an object"]
    supplied = _snapshots(list(catalogues), _Report())
    problems = []
    add = problems.append
    for key, ok in (("schema", lambda x: x == "library-answer/1"), ("library", lambda x: _isstr(x) and bool(x)),
                    ("version", lambda x: _isstr(x) and bool(x)), ("command", lambda x: _isstr(x) and bool(x)),
                    ("ok", lambda x: isinstance(x, bool)), ("private", lambda x: isinstance(x, bool)),
                    ("notes", lambda x: isinstance(x, list) and all(_isstr(i) for i in x)),
                    ("cut", lambda x: isinstance(x, bool))):
        if key not in document:
            add(f"Q27 the envelope lacks `{key}`")
        elif not ok(document[key]):
            add(f"Q27 `{key}` has the wrong type or value")
    notes = [n for n in document.get("notes", []) if _isstr(n)] if isinstance(document.get("notes"), list) else []
    data = document.get("data")
    ok_ = document.get("ok")
    if ok_ is True:
        if not isinstance(data, dict):
            add("Q27 an answer with ok true has no `data` object")
        if "error" in document:
            add("Q27 an answer with ok true holds an `error`")
    elif ok_ is False:
        err = document.get("error")
        if not isinstance(err, dict) or not _isstr(err.get("code")) or not _isstr(err.get("message")):
            add("Q28 an answer with ok false has no `error` with a code and a message")
        elif err["code"] not in _ERROR_CODES:
            add(f"Q28 the error code `{fold_line(err['code'])[:30]}` is not one of the contract's")
    more = data.get("more") if isinstance(data, dict) else None
    if document.get("cut") is True and ok_ is True and not (_isint(more) and more >= 1):
        add("Q29 cut is true but data.more does not count what was left out")
    if document.get("cut") is False and _isint(more) and more > 0:
        add("Q37 data.more counts left-out entries but cut is false")
    if document.get("cut") is False and any(n.lower().startswith("cut:") for n in notes):
        add("Q37 a note says something was cut but cut is false")
    fold = _Folder(path)
    states = _states(fold, as_of)
    texts = list(_strings(document))
    shown = list(_dicts_ctx(data)) if ok_ is True else []
    shown_texts = list(_strings(data)) if ok_ is True else []
    stated = False
    state_shown = False
    # a writing command run without --data writes nothing and names the ID it would take (design notes: a dry run)
    would_be = isinstance(data, dict) and data.get("written") is False
    for d, ctx in shown:
        did = d.get("id")
        if _isstr(did) and ANY_ID.match(did):
            kind = {"ASQ": "question", "ASG": "assignment", "ANS": "answer", "DEC": "decision"}[did[:3]]
            if fold.get(kind, did) is None and not would_be:
                add(f"Q32 {did} is shown but is not a stored record")
        if _isstr(d.get("question")) and ANY_ID.match(d["question"]) and fold.get("question", d["question"]) is None:
            add(f"Q32 {d['question']} is named but is not a stored question")
        for key in ("state", "status"):
            val = d.get(key)
            if not _isstr(val):
                continue
            if val in ("accepted", "rejected"):
                add(f"Q10 the reserved word `{val}` is shown as a state (only the -stated words are built)")
            if val in STATES and _isstr(did) and did in states:
                state_shown = True
                if val != states[did]:
                    if not (val == "expired" and as_of is None and _date(fold.get("question", did).get("due"))
                            and states[did] not in ("superseded", "accepted-stated")):
                        add(f"Q08 {did} is shown as {val}, derived {states[did]}")
            if val in ("accepted-stated", "rejected-stated"):
                stated = True
        for key in ("trust_status", "trust"):
            tv = d.get(key)
            word = tv.get("status") if isinstance(tv, dict) else tv
            if _isstr(word) and word in ("reviewed", "tested"):
                add(f"Q12 trust is shown as {word}, which no data file can make")
            elif _isstr(word) and key == "trust_status" and word not in TRUST_WORDS:
                add("Q12 a trust word that is not one of skeleton, drafted, reviewed, tested")
        if _isstr(d.get("answer_status")):
            _shown_status(fold, states, add, d, d.get("id"))
            stated = stated or d["answer_status"] == "stated"
        if _isstr(did) and did.startswith("ANS-") and fold.get("answer", did) is not None \
                and not set(d) <= {"id", "kind", "word"}:       # the answer itself, not a reference to it
            _shown_answer(fold, add, d, did, ctx)
        # a decision shown: stale or stated
        if "answer_sha256" in d and _isstr(d.get("answer")) and "decision" in d:
            a = fold.get("answer", d["answer"])
            if a is not None and d["answer_sha256"] not in _answer_hashes(a):
                if not any("stale" in n.lower() for n in notes):
                    add("Q25 a decision that does not match its answer is shown without a stale note")
            else:
                stated = True
        if "question_sha256" in d and _isstr(d.get("question")) and (_isstr(did) and did.startswith("ANS-")):
            q = fold.get("question", d["question"])
            if q is not None and d["question_sha256"] not in _question_hashes(q) and not any("stale" in n.lower() for n in notes):
                add("Q43 an answer that does not match its question is shown without a stale note")
        for row in d.get("block_checks") if _checks_ok(d.get("block_checks")) else []:
            if row["checked"] and row["catalogue"] is not None and row["catalogue"]["library"] not in supplied \
                    and not any("not known" in n.lower() for n in notes):
                add("Q42 a checked question is shown without saying its staleness is not known")
                break
    if any(re.search(r"(accepted|rejected)-stated", t) for t in shown_texts):
        stated = True
    if stated and not any("stated" in n for n in notes):
        add('Q10 a stated decision is shown without the word "stated" in the notes')
    if document.get("command") == "export" and isinstance(data, dict) and isinstance(data.get("context"), dict):
        entries = data["context"].get("questions")
        if isinstance(entries, list) and any(isinstance(e, dict) and e.get("by_model") is True for e in entries) \
                and not any("drafted by a model" in n for n in notes):
            add("Q44 an export holds a model's answer and the notes do not say a model drafted it")
        if isinstance(data["context"].get("generated"), type(None)) and not any("generated is null" in n for n in notes):
            add("Q21 an export with a null `generated` does not say why in the notes")
    if state_shown and as_of is None and not any("expir" in n.lower() for n in notes) \
            and not any(isinstance(d.get("state"), str) and d["state"] == "expired" for d, _ in shown):
        add("Q08 a state is shown with no --as-of and the notes do not say expiry was not checked")
    _scan_texts(add, texts, notes, path)
    if document.get("command") == "describe":
        if any(_isstr(t) and re.search(r"\b(ASQ|ASG|ANS|DEC)-\d{4}\b", t) for t in shown_texts):
            add("Q22 describe shows a record of the data folder")
        _check_describe(add, data)
    return sorted(set(problems))


def _shown_status(fold, states, add, d, qid):
    status = d["answer_status"]
    if status not in ("stated", "suggested"):
        add("Q13 an answer status that is neither stated nor suggested")
        return
    if _isstr(qid) and qid in states:
        answers = _current_answers(fold, qid)
        if status == "stated" and states[qid] != "accepted-stated":
            add(f"Q13 {qid} shows an answer as stated, but its derived state is {states[qid]}")
        if status == "suggested" and states[qid] == "accepted-stated" \
                and not any(fold.get("answer", a).get("by_model") is True for a in answers):
            add(f"Q13 {qid} is accepted-stated but its answer is shown as suggested")


def _shown_answer(fold, add, d, aid, ctx=()):
    a = fold.get("answer", aid)
    q = fold.get("question", a.get("question"))
    accepted = False
    if q is not None and a.get("question_sha256") in _question_hashes(q):
        w = _winner(fold, aid)
        accepted = bool(w) and fold.get("decision", w)["decision"] == "accept"
        if a.get("question") in _replaced(fold):
            accepted = False
    around = [x for x in (d,) + tuple(ctx)]
    flag = any(x.get("suggested") is True or "suggested" in [v for v in x.values() if _isstr(v)] for x in around)
    marked_stated = any("stated" in [v for v in x.values() if _isstr(v)] for x in around)
    if (not accepted or a.get("by_model") is True) and not flag and not (accepted and marked_stated):
        add(f"Q13 {aid} is an unaccepted or model answer shown without `suggested`")
    if marked_stated and not accepted:
        add(f"Q44 {aid} is shown as stated but no person's accepting decision stands")


def _check_describe(add, data):
    if not isinstance(data, dict):
        return
    for t in data.get("tools", []) if isinstance(data.get("tools"), list) else []:
        if not isinstance(t, dict):
            continue
        cmd = t.get("command")
        if cmd in _WRITING or (_isstr(t.get("name")) and re.search(r"_(ask|collect|assign|answer|accept|reject)\Z", t["name"])):
            add(f"Q23 the MCP tool {fold_line(str(t.get('name')))[:30]} records something")
        ann = t.get("annotations") if isinstance(t.get("annotations"), dict) else t
        if "readOnlyHint" in ann and ann["readOnlyHint"] is not True:
            add("Q23 an MCP tool is not read-only")
        args = t.get("arguments")
        names = list(args) if isinstance(args, (list, dict)) else []
        if any(_isstr(n) and n.casefold() in _PERSON_ARGS for n in names):
            add("Q23 an MCP tool takes a person's name as an argument")
    cmds = data.get("commands")
    if isinstance(cmds, list):
        for c in cmds:
            if isinstance(c, dict) and _isstr(c.get("name")) and "action_effect" in c:
                want = "changes" if c["name"] in _WRITING else "read-only"
                if c["action_effect"] != want:
                    add(f"Q27 the command {c['name']} declares action_effect {fold_line(str(c['action_effect']))[:20]}, "
                        f"the design says {want}")


def _shown_like(shown, stored):
    """Whether a shown text can be a stored one: its one-line reading, cut short, or withheld as a placeholder."""
    if not _isstr(shown):
        return False
    if shown.startswith("[withheld:"):
        return True
    return fold_line(str(stored)).startswith(shown.strip())


def check_context(document, path, as_of=None):
    """Problems in one `asq-context/1` export against the folder it was made from: it holds only that library's
    questions, each with an answer the folder stores, and the stated and suggested marks agree with the derived states."""
    _check_as_of(as_of)
    document = _parse(document)
    if isinstance(document, str):
        return ["Q27 " + document]
    if not isinstance(document, dict):
        return ["Q27 the export is not an object"]
    problems = []
    add = problems.append
    if document.get("schema") != "asq-context/1":
        add("Q27 the schema is not asq-context/1")
    lib = document.get("library")
    if not (_isstr(lib) and PLAIN_ID.match(lib)):      # the library is whoever asked: a token, a role or a name
        add("Q27 `library` is not a plain token")
    if not (_isstr(document.get("version")) and document["version"]):
        add("Q27 `version` is missing")
    if document.get("generated") is not None and not _date(document.get("generated")):
        add("Q21 `generated` is neither a date YYYY-MM-DD nor null (null when no --as-of was given: nothing reads a clock)")
    if as_of is not None and document.get("generated") != as_of:
        add("Q21 `generated` is not the --as-of date the export was made with")
    entries = document.get("questions")
    if not isinstance(entries, list):
        return sorted(set(problems + ["Q27 `questions` is not a list"]))
    fold = _Folder(path)
    states = _states(fold, as_of)
    seen = set()
    for n, e in enumerate(entries, 1):
        where = f"entry {n}"
        if not isinstance(e, dict):
            add(f"Q27 {where} is not an object")
            continue
        missing = [k for k in CONTEXT_ENTRY if k not in e]
        if missing:
            add(f"Q27 {where} lacks `{missing[0]}`")
            continue
        extra = [k for k in e if k not in CONTEXT_ENTRY]
        if extra:
            add(f"Q27 {where} holds the key `{fold_line(str(extra[0]))[:30]}`, which the design does not give")
        qid = e["id"]
        q = fold.get("question", qid)
        if q is None:
            add(f"Q32 {where}: {fold_line(str(qid))[:20]} is not a stored question")
            continue
        if qid in seen:
            add(f"Q27 {qid} is listed twice")
        seen.add(qid)
        if not (_isstr(lib) and tok(q.get("asked-by")) == tok(lib)):
            add(f"Q27 {qid} was not asked by {fold_line(str(lib))[:20]}: the export holds only that library's questions")
        for k_out, k_rec in (("kind", "kind"), ("priority", "priority")):
            if e[k_out] != q.get(k_rec):
                add(f"Q27 {qid} shows another {k_out} than the stored question")
        if _isstr(e["text"]) and "[withheld:" not in e["text"] and e["text"] != fold_line(str(q.get("text") or "")):
            add(f"Q27 {qid} shows another text than the stored question")
        answers = [aid for aid in fold.ids("answer") if fold.get("answer", aid).get("question") == qid]
        if not answers:
            add(f"Q27 {qid} has no stored answer: the export holds answered questions only")
            continue
        match = [aid for aid in answers
                 if _shown_like(e["answer"], fold.get("answer", aid).get("text"))
                 and _shown_like(e["answer_by"], fold.get("answer", aid).get("by"))
                 and fold.get("answer", aid).get("date") == e["answer_date"]]
        if not match:
            add(f"Q27 {qid} shows an answer that is not a stored answer of it")
            continue
        got = e["answer_id"] if e["answer_id"] in match else match[0]      # two answers can read alike: the entry names its own
        a = fold.get("answer", got)
        held = a.get("evidence")
        same_evidence = isinstance(e["evidence"], list) and isinstance(held, list) and len(e["evidence"]) == len(held) and \
            all(x == y or (_isstr(x) and x.startswith("[withheld:")) for x, y in zip(e["evidence"], held))
        if e["confidence"] != a.get("confidence") or not same_evidence:
            add(f"Q27 {qid} shows another confidence or evidence than the stored answer")
        status = e["answer_status"]
        if status not in ("stated", "suggested"):
            add(f"Q13 {qid} has an answer_status that is neither stated nor suggested")
            continue
        winner = _winner(fold, got)
        accepted = (states.get(qid) == "accepted-stated" and a.get("question_sha256") in _question_hashes(q)
                    and winner is not None and fold.get("decision", winner)["decision"] == "accept")
        if status == "stated" and not accepted:
            add(f"Q13 {qid} marks an answer stated without an accepting decision that counts")
        if status == "suggested" and accepted:
            add(f"Q13 {qid} marks an accepted answer suggested (a model's too: it is stated, and by_model says who drafted it)")
        if e["state"] != states.get(qid):
            add(f"Q08 {qid} shows the state {fold_line(str(e['state']))[:30]}, derived {states.get(qid)}")
        if e["answer_id"] != got:
            add(f"Q27 {qid} names {fold_line(str(e['answer_id']))[:20]} as its answer, but the entry shows {got}")
        if e["by_model"] is not a.get("by_model"):
            add(f"Q44 {qid} shows by_model as {e['by_model']!r}, the stored answer says {a.get('by_model')!r}")
    for qid in fold.ids("question"):
        q = fold.get("question", qid)
        if _isstr(lib) and tok(q.get("asked-by")) == tok(lib) and qid not in seen \
                and any(fold.get("answer", a).get("question") == qid for a in fold.ids("answer")):
            problems.append(f"NOTE {qid} was asked by {lib} and has an answer, but is not in the export")
    _scan_texts(add, list(_strings(document)), None, path)      # the notes of the answer around it are not here
    # a note is not a problem: split them out
    return sorted(p for p in set(problems) if not p.startswith("NOTE "))


# ---- the command line -----------------------------------------------------------------------------------------------

def main(argv=None):
    parser = argparse.ArgumentParser(prog="python3 -m asqlib.lint", add_help=True,
                                     description="Check an ASQ data folder against the design's invariants.")
    parser.add_argument("--data", required=True, metavar="DIR")
    parser.add_argument("--catalogue", action="append", default=[], metavar="FILE")
    parser.add_argument("--as-of", dest="as_of", default=None, metavar="D")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
    except SystemExit as e:
        return 0 if e.code in (0, None) else 2
    try:
        problems, notes = check_folder(args.data, args.catalogue, args.as_of)
    except FolderUnreadable as e:
        out = {"ok": False, "error": "the data folder cannot be read: " + str(e), "problems": [], "notes": []}
        print(json.dumps(out, sort_keys=True) if args.json else "cannot read the data folder: " + str(e))
        return 2
    if args.json:
        print(json.dumps({"ok": not problems, "problems": problems, "notes": notes}, sort_keys=True, indent=1))
    else:
        for line in problems:
            print("problem: " + line)
        for line in notes:
            print("note: " + line)
        print(f"{len(problems)} problems, {len(notes)} notes")
    return 1 if problems else (3 if notes else 0)


if __name__ == "__main__":
    sys.exit(main())
