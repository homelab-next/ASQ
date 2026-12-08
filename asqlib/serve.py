"""The answers (design 6): get, list, gaps, over a data folder of stored records. The command line and the MCP server both
answer with these, so a question gets one answer wherever it is asked. Nothing is written, run or fetched; state, trust and
staleness are derived here on every call from the records present.
"""

import difflib
import re

from . import answer as view, contract, snapshot, state, store, text
from .canon import sha256
from .model import (KIND_ORDER, KINDS, KINDS_OF_QUESTION, LIST_CAP, NOTE_CAP, NOTES, OTHER, PRIORITIES, ROWS_CAP, STATES)

QUERY_CAP = 200
QUERY_WORDS = 10


class Refusal(Exception):
    """What a question is answered with when it cannot be answered: a code of the contract and what would be right."""

    def __init__(self, code, message, nearest=(), notes=()):
        super().__init__(message)
        self.code, self.nearest, self.notes = code, list(nearest), list(notes)


class Item:
    """A record as it is shown: its words, its sections as lines, its safe form and the notes of its cuts."""

    def __init__(self, library, record):
        derived = library.derived
        shown = view.Shown()
        self.record, self.id, self.kind = record, record.id, record.kind
        self.title = view.title(record, shown)
        self.status = derived.trust(record)
        self.state = view.state_of(record, derived)
        self.standing = derived.standing[record.id] if record.kind == "decision" else None
        self.sections = view.sections(record, derived, shown)
        self.texts = {name: "\n".join(lines) for name, lines in self.sections.items()}
        self.fields = view.safe_record(record, derived, shown)
        self.line = view.status_line(record, derived)
        self.notes = shown.notes
        body = {"id": self.id, "kind": self.kind, "title": self.title, "sections": self.texts, "status": self.status,
                "state": self.state, "standing": self.standing}
        self.sha256 = sha256(body)


class Library:
    def __init__(self, folder, private, as_of=None):
        self.store = store.read(folder)
        self.as_of = as_of
        self.derived = state.derive(self.store, as_of)
        self.private = private
        self._items = {}

    def item(self, record):
        if record.id not in self._items:
            self._items[record.id] = Item(self, record)
        return self._items[record.id]

    def records(self, kinds=KIND_ORDER):
        return view.order(r for kind in kinds for r in self.store.records[kind].values())

    def folder_notes(self):
        """What is odd about the folder, shown up to NOTE_CAP; the rest is counted."""
        notes = self.store.notes + self.derived.notes
        if len(notes) <= NOTE_CAP:
            return notes
        return notes[:NOTE_CAP] + [f"and {len(notes) - NOTE_CAP} more notes about the data folder"]

    def incomplete(self):
        return bool(self.store.notes or self.derived.notes)


def nearest_ids(library, given):
    """Up to three valid IDs near a given one: the numerically nearest of its kind, else the likest text."""
    match = re.fullmatch(r"([A-Za-z]{3})-([0-9]+)", given)
    if match:
        prefix, number = match.group(1).upper(), int(match.group(2))
        for kind, (_, _, known) in KINDS.items():
            if known == prefix:
                records = sorted(library.store.records[kind].values(), key=lambda r: (abs(r.number - number), r.number))
                if records:
                    return [r.id for r in records[:3]]
    return difflib.get_close_matches(given, library.store.ids(), n=3, cutoff=0.5)


def _token(value, name):
    if not isinstance(value, str) or not text.TOKEN.fullmatch(value):
        raise Refusal("bad-input", f"{name} must be a plain token: letters, digits and . _ : - (at most 100)")
    return value


def _limit(value):
    if value is None:
        return ROWS_CAP
    if type(value) is not int or not 1 <= value <= ROWS_CAP:
        raise Refusal("bad-input", f"limit must be a whole number from 1 to {ROWS_CAP}")
    return value


def _query(value):
    if not isinstance(value, str) or not value.strip() or len(value) > QUERY_CAP:
        raise Refusal("bad-input", f"query must be a text of 1 to {QUERY_CAP} characters")
    words = re.findall(r"[a-z0-9]+", text.fold(value))
    if not words:
        raise Refusal("bad-input", "query holds no letter or digit")
    return sorted(set(words))[:QUERY_WORDS]


def _notes(library, extra=()):
    return library.folder_notes() + list(extra)


def check_date(value, name="as-of"):
    """None, or a real calendar date YYYY-MM-DD; else a Refusal."""
    if value is not None and not text.is_date(value):
        raise Refusal("bad-input", f"{name} must be a real calendar date written YYYY-MM-DD")
    return value


NO_EXPIRY = "expiry was not checked: no --as-of date was given, so no question is shown as expired"


def _expiry(library):
    return [] if library.as_of is not None else [NO_EXPIRY]


def get(library, ident, section=None, snaps=None):
    """(the answer, whether it is served incomplete)."""
    snaps = snaps or snapshot.load([])
    ident = _token(ident, "id")
    record = library.store.find(ident)
    if record is None:
        if any(ident in found for found in library.store.duplicates.values()):
            raise Refusal("rejected", f"{ident} is in more than one file, so none is served until a person removes one",
                          notes=library.folder_notes())
        near = nearest_ids(library, ident)
        word = "ID" if len(near) == 1 else "IDs"
        said = f"unknown ID {text.safe_id(ident)}" + (f"; nearest valid {word}: {', '.join(near)}" if near else "")
        raise Refusal("unknown-id", said, near)
    item = library.item(record)
    if section is not None:
        if not isinstance(section, str) or section not in view.SECTIONS[item.kind]:
            raise Refusal("unknown-section", f"unknown section for {ident}; the sections of a {item.kind} are: "
                          f"{', '.join(view.SECTIONS[item.kind])}", view.SECTIONS[item.kind])
        body = item.texts.get(section, "")
        missing = [] if section in item.texts else [section]
    else:
        body = "\n\n".join(f"{view.TITLES[name]}\n" + "\n".join(f"  {line}" for line in item.sections[name])
                           for name in item.sections)
        missing = []
    derived, extra, stale, related = library.derived, [], False, []
    staleness = "not-applicable"
    if item.kind == "question":
        for a in derived.fresh_answers(ident):
            related.append({"id": a.id, "kind": "answer", "word": derived.answer_status(a)})
        for a in derived.stale_answers(ident):
            related.append({"id": a, "kind": "answer", "word": "stale"})
            extra.append(NOTES["stale_answer"])
            stale = True
        for g in derived.assignments_of(ident):
            related.append({"id": g.id, "kind": "assignment", "word": "fresh" if derived.assignment_fresh[g.id] else "stale"})
            if not derived.assignment_fresh[g.id]:
                extra.append(NOTES["stale_assignment"])
                stale = True
        for q in derived.replaced_by.get(ident, []):
            related.append({"id": q, "kind": "question", "word": "replaces"})
        if item.state in ("accepted-stated", "rejected-stated"):
            extra.append(NOTES["stated"])
        if item.state == "superseded":
            extra.append(f"superseded: {', '.join(derived.replaced_by[ident])} replaces this question; "
                         "its answers and decisions count for nothing")
        for a in derived.fresh_answers(ident):
            if derived.stale_decisions(a.id):
                extra.append(NOTES["stale"])
                stale = True
        word, said = snaps.staleness(record.fields)
        staleness = word
        if said:
            extra.append(said)
        stale = stale or word == "stale"
        extra += _expiry(library)
    elif item.kind == "answer":
        q = library.store.get("question", record.fields["question"])
        if q is not None:
            related.append({"id": q.id, "kind": "question", "word": derived.state[q.id]})
        for d in derived.decisions_of(ident):
            related.append({"id": d, "kind": "decision", "word": derived.standing[d]})
        if derived.stale_decisions(ident):
            extra.append(NOTES["stale"])
            stale = True
        if not derived.answer_fresh.get(ident, False) and q is not None:
            extra.append(NOTES["stale_answer"])
            stale = True
        if derived.answer_status(record) == "stated":
            extra.append(NOTES["stated"])
        if record.fields["by_model"]:
            extra.append("suggested: a model drafted this answer; it counts for nothing until a person accepts it")
    elif item.kind == "assignment":
        q = library.store.get("question", record.fields["question"])
        if q is not None:
            related.append({"id": q.id, "kind": "question", "word": derived.state[q.id]})
        if not derived.assignment_fresh.get(ident, True):
            extra.append(NOTES["stale_assignment"])
            stale = True
    elif item.kind == "decision":
        named = library.store.get("answer", record.fields["answer"])
        if named is not None:
            related = [{"id": named.id, "kind": "answer", "word": derived.answer_status(named)}]
        if record.fields["decision"] in ("accept", "reject"):
            extra.append(NOTES["stated"])
        if item.standing == "stale":
            extra.append(NOTES["stale"])
            stale = True
    if any(r["word"] in ("accepted-stated", "rejected-stated", "stated") for r in related) and NOTES["stated"] not in extra:
        extra.append(NOTES["stated"])      # a stated word is shown beside the record, so say so
    data = {"id": item.id, "kind": item.kind, "title": item.title, "section": section, "text": body, "missing": missing,
            "state": item.state, "standing": item.standing, "sections": list(item.sections), "related": related,
            "staleness": staleness, "sha256": item.sha256, "record": item.fields}
    if item.kind == "answer":
        data["answer_status"] = derived.answer_status(record)
    notes = _notes(library, snaps.notes + [n for n in dict.fromkeys(extra)] + item.notes)
    return contract.answer("get", data, trust=contract.trust(item.status, None, item.line), notes=notes,
                           private=library.private), stale or snaps.problem or library.incomplete()


def _row(item, matched=None):
    f = item.fields
    row = {"id": item.id, "kind": f["kind"], "title": item.title, "status": item.status, "state": item.state,
           "priority": f["priority"], "due": f["due"], "asked-by": f["asked-by"], "answerable-by": f["answerable-by"]}
    if matched is not None:
        row["matched"] = matched
    return row


def _same(value, wanted):
    return isinstance(value, str) and text.fold(value) == text.fold(wanted)


def list_(library, kind=None, state_word=None, priority=None, for_library=None, answerable_by=None, query=None, limit=None,
          snaps=None):
    snaps = snaps or snapshot.load([])
    kind = None if kind is None else _token(kind, "kind")
    for_library = None if for_library is None else _token(for_library, "for-library")
    answerable_by = None if answerable_by is None else _line(answerable_by, "answerable-by")
    if priority is not None and priority not in PRIORITIES:
        raise Refusal("bad-input", f"priority must be one of: {', '.join(PRIORITIES)}", PRIORITIES)
    if state_word is not None and state_word not in STATES:
        raise Refusal("bad-input", f"state must be one of: {', '.join(STATES)}", STATES)
    words = None if query is None else _query(query)
    limit = _limit(limit)
    rows = []
    for record in library.records(("question",)):
        item = library.item(record)
        f = record.fields
        if kind is not None and not _same(f["kind"], kind):
            continue
        if priority is not None and f["priority"] != priority:
            continue
        if state_word is not None and item.state != state_word:
            continue
        if for_library is not None and not _same(f["asked-by"], for_library):
            continue
        if answerable_by is not None and not _same(f["answerable-by"], answerable_by):
            continue
        matched = None
        if words is not None:
            hay = text.fold(" ".join([item.id, f["kind"], f["text"], f["why"], f["asked-by"] or "", f["answerable-by"] or "",
                                      *f["blocks"]]))
            matched = [w for w in words if w in hay]
            if len(matched) != len(words):
                continue
        rows.append((item, matched))
    shown = [_row(item, matched) for item, matched in rows[:limit]]
    more = len(rows) - len(shown)
    notes = _notes(library, snaps.notes + [n for item, _ in rows[:limit] for n in item.notes])
    stale, unknown = False, 0
    for item, _ in rows[:limit]:
        word, said = snaps.staleness(item.record.fields)
        if word == "stale":
            notes.append(f"{item.id}: {said}")
            stale = True
        unknown += word == "not-known"
    if unknown:
        notes.append(f"staleness not known for {unknown} checked {'question' if unknown == 1 else 'questions'}: no catalogue "
                     "snapshot was supplied for the library, so none is shown as fresh")
    if any(row["state"] in ("accepted-stated", "rejected-stated") for row in shown):
        notes.append(NOTES["stated"])
    notes += _expiry(library)
    data = {"total": len(rows), "items": shown, "more": more}
    return contract.answer("list", data, notes=list(dict.fromkeys(notes)), cut=more > 0,
                           private=library.private), stale or snaps.problem or library.incomplete()


GAP_STATES = ("open", "assigned", "expired", "rejected-stated")


def gaps(library, limit=None, snaps=None):
    """Questions with no answer a person has not rejected, and questions past their due date (design Q3: both)."""
    snaps = snaps or snapshot.load([])
    limit = _limit(limit)
    found, stale, notes = [], False, []
    for record in library.store.ordered("question"):
        item = library.item(record)
        f = item.fields
        word, said = snaps.staleness(record.fields)
        row = {"id": item.id, "kind": f["kind"], "title": item.title, "state": item.state, "priority": f["priority"],
               "due": f["due"], "answerable-by": f["answerable-by"]}
        if item.state in GAP_STATES:
            found.append({**row, "type": "expired" if item.state == "expired" else "no-answer"})
        if word == "stale" and item.state != "superseded":
            stale = True
            found.append({**row, "type": "question-stale"})
            notes.append(f"{record.id}: {said}")
    shown = found[:limit]
    shown_ids = {row["id"] for row in shown}
    for record in library.store.ordered("question"):
        if record.id in shown_ids:
            notes += library.item(record).notes      # what was cut or withheld in a title shown
    types = {}
    for row in found:
        types[row["type"]] = types.get(row["type"], 0) + 1
    more = len(found) - len(shown)
    data = {"total": len(found), "types": types, "items": shown, "more": more}
    if any(row["state"] in ("accepted-stated", "rejected-stated") for row in shown):
        notes.append(NOTES["stated"])
    notes += _expiry(library)
    return contract.answer("gaps", data, notes=_notes(library, snaps.notes + list(dict.fromkeys(notes))), cut=more > 0,
                           private=library.private), stale or snaps.problem or library.incomplete()


def _line(value, name):
    if not isinstance(value, str) or not text.one_line(value)[0]:
        raise Refusal("bad-input", f"{name} must be a text")
    return value


def run(lib, command, snaps=None, **arguments):
    """(the answer, the exit code) of a command over a library; a Refusal becomes a failure answer."""
    try:
        if command == "get":
            document, incomplete = get(lib, arguments.get("id"), arguments.get("section"), snaps)
        elif command == "list":
            document, incomplete = list_(lib, arguments.get("kind"), arguments.get("state"), arguments.get("priority"),
                                         arguments.get("for_library"), arguments.get("answerable_by"),
                                         arguments.get("query"), arguments.get("limit"), snaps)
        elif command == "gaps":
            document, incomplete = gaps(lib, arguments.get("limit"), snaps)
        else:
            raise ValueError(command)
    except Refusal as refusal:
        document, incomplete = contract.failure(command, refusal.code, str(refusal), nearest=refusal.nearest,
                                                notes=refusal.notes, private=lib.private), False
    return document, contract.exit_of(document, incomplete)
