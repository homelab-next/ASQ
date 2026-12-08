"""The writes on a stored question: `assign` (who is asked, by when), `answer` (text, who, when, evidence as hashes and
locators only, bound to the question's hash) and `accept` / `reject` (a person's decision on an ANSWER, bound to the answer's
hash).

A decision is its own record and a typed name proves nothing: what is written is a CLAIM in a file, so every output that shows it
says `accepted-stated` or `rejected-stated` and that it is not an authenticated record. A decision never edits the answer.
A model's answer (`--by-model`) is stored with `by_model: true`, is always `suggested`, and counts for nothing until a person
accepts it. Text (`--by`, `--to`, `--text`, `--reason`) is read as one printable line and is screened when shown. Without
`--data` nothing is written: the command says what it would do. Every write goes through `write.guard` first.
"""

import copy
import difflib
import re

from . import answer as view, contract, state as derive_state, store as store_module, text, write
from .canon import dumps
from .model import (CONFIDENCES, DECISION_WORDS, DEFAULT_CONFIDENCE, DEFAULT_ROWS, EVIDENCE_CAP, GAP, KINDS, NOTE_CAP, NOTES,
                    TEXT_CAP)

STATED = {"accept": "accepted-stated", "reject": "rejected-stated"}
HEX = re.compile(r"[0-9a-f]{64}")
_HOST = re.compile(r"\b[a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,}\b|\b[0-9]{1,3}(?:\.[0-9]{1,3}){3}\b|@", re.I)


class Refuse(Exception):
    def __init__(self, code, message, problems=(), nearest=(), notes=()):
        super().__init__(message)
        self.code, self.problems, self.nearest, self.notes = code, list(problems), list(nearest), notes


def _line(value, option, required):
    """(the one-line reading, whether it hid something, whether it was cut)."""
    if not isinstance(value, str):
        raise Refuse("bad-input", f"{option} must be a text")
    line, cut = text.one_line(value)
    if required and not line:
        raise Refuse("bad-input", f"{option} holds no text")
    return line, text.hides(value), cut


def _date(value, option="date"):
    if not text.is_date(value):
        raise Refuse("bad-input", f"{option} must be a real calendar date written YYYY-MM-DD")
    return value


def _question(library, ident, root):
    store = library.store
    question = store.get("question", ident) if isinstance(ident, str) else None
    if question is None:
        if isinstance(ident, str) and ident in store.duplicates["question"]:
            raise Refuse("rejected", f"{ident} is in more than one file, so nothing is written until a person removes one")
        near = difflib.get_close_matches(ident if isinstance(ident, str) else "", [q.id for q in store.ordered("question")],
                                         n=3, cutoff=0.5)
        raise Refuse("unknown-id", f"unknown question ID {text.safe_id(ident)}"
                     + (f"; nearest valid {'ID' if len(near) == 1 else 'IDs'}: {', '.join(near)}" if near else ""),
                     nearest=near)
    return question


def _folder_check(library, root, kind):
    if root is not None and library.store.duplicates[kind]:
        raise Refuse("rejected", f"two files hold one {kind} ID: nothing is stored until a person removes one of them")


def _commit(library, root, kind, record):
    """(the record with its ID, whether it was written). The ID is the highest number plus one; a number found taken since the
    folder was read is skipped. Refuse where the checker says no or the write fails."""
    prefix, number, folder = KINDS[kind][2], library.store.numbers[kind], None
    while True:
        number += 1
        record["id"] = f"{prefix}-{number:04d}"
        if root is None:
            return record, False
        try:
            if folder is None:
                write.guard(root, [(KINDS[kind][0], f"{record['id']}.json", dumps(record))])
                folder = write.folder(root, KINDS[kind][0])
            write.once(folder, f"{record['id']}.json", dumps(record))
            return record, True
        except FileExistsError:
            continue
        except write.Refused as refused:
            raise Refuse("rejected", "the checker refuses what would be stored, so nothing was stored",
                         problems=refused.problems[:20]) from None
        except (OSError, write.FolderError):
            raise Refuse("rejected", f"{record['id']} could not be written; nothing was stored") from None


def _state_after(library, kind, record):
    """The question's state once `record` is among the records (no --as-of: expiry is not asked of a write)."""
    store = copy.copy(library.store)
    store.records = {k: dict(v) for k, v in library.store.records.items()}
    fields = {key: value for key, value in record.items() if key not in ("schema", "id")}
    store.records[kind][record["id"]] = store_module.Record(kind, record["id"], fields, "0" * 64, "")
    return derive_state.derive(store).state


def _failure(command, library, refusal):
    document = contract.failure(command, refusal.code, str(refusal), problems=refusal.problems, nearest=refusal.nearest,
                                notes=refusal.notes, private=library.private)
    return document, contract.exit_of(document)


def _finish(command, library, data, notes, shown, cut, incomplete=False):
    notes = list(dict.fromkeys(notes + shown.notes + library.folder_notes()))
    if len(notes) > NOTE_CAP:
        notes = notes[:NOTE_CAP] + [f"and {len(notes) - NOTE_CAP} more notes"]
    document = contract.answer(command, data, notes=notes, cut=cut, private=library.private)
    return document, contract.exit_of(document, library.incomplete() or cut or incomplete)


def _hidden_notes(pairs):
    return [f"{label}: invisible or control characters were removed" for label, hid in pairs if hid]


def _cut_notes(pairs):
    return [f"cut: {label} is longer than {TEXT_CAP} characters" for label, cut in pairs if cut]


def _dry(root, notes, what="ID"):
    if root is None:
        notes.append(f"nothing was stored: no --data folder was given; the {what} shown is the one it would take")


# ---- assign ----------------------------------------------------------------------------------------------------------------

def run_assign(library, root, ident, to, by, date, due, overlay=None):
    try:
        return _assign(library, root, ident, to, by, date, due, overlay)
    except Refuse as refusal:
        return _failure("assign", library, refusal)


def _assign(library, root, ident, to, by, date, due, overlay):
    _date(date)
    if due is not None:
        _date(due, "due")
    to_line, to_hid, to_cut = _line(to, "--to", True)
    by_line, by_hid, by_cut = _line(by, "--by", True)
    question = _question(library, ident, root)
    _folder_check(library, root, "assignment")
    shown, notes = view.Shown(), []
    record = {"schema": KINDS["assignment"][1], "id": None, "question": question.id, "question_sha256": question.sha256,
              "to": to_line, "by": by_line, "date": date, "due": due}
    if question.id in library.derived.superseded:
        notes.append(f"{question.id} is replaced by {', '.join(library.derived.replaced_by[question.id])}: this assignment "
                     "counts for nothing")
    wanted = None if overlay is None else overlay.routing.get(question.fields["kind"].upper())
    if wanted is not None and text.fold(wanted) != text.fold(to_line):
        notes.append(f"routing: the private folder names {shown.line(wanted, 'the routing role', 100)} for "
                     f"{question.fields['kind']} questions, not {shown.line(to, '--to', 100)}")
    record, written = _commit(library, root, "assignment", record)
    notes += _hidden_notes([("--to", to_hid), ("--by", by_hid)]) + _cut_notes([("--to", to_cut), ("--by", by_cut)])
    _dry(root, notes)
    after = _state_after(library, "assignment", record)[question.id]
    data = {"written": written, "id": record["id"], "question": question.id, "question_sha256": question.sha256,
            "to": shown.line(to, f"to of {record['id']}"), "by": shown.line(by, f"by of {record['id']}"), "date": date,
            "due": due, "question_state": after}
    data["text"] = f"{record['id']} {'written' if written else 'would be written'}: {question.id} is asked of {data['to']}"
    return _finish("assign", library, data, notes, shown, to_cut or by_cut)


# ---- answer ----------------------------------------------------------------------------------------------------------------

def _evidence(values):
    """(the entries kept, the notes): a hash or a locator; a URL, a path or a host name is refused (design 3.2)."""
    kept, notes, hid, cut = [], [], False, False
    for value in values:
        line, was_cut = text.one_line(value) if isinstance(value, str) else ("", False)
        if not line:
            raise Refuse("bad-input", "--evidence must be a hash or a locator, not empty")
        if not HEX.fullmatch(line):
            if "://" in line or "/" in line or "\\" in line or _HOST.search(line):
                raise Refuse("bad-input", "--evidence is a hash or a locator only: no URL, no file path, no host name")
        hid = hid or text.hides(value)
        cut = cut or was_cut
        kept.append(line)
    if len(kept) > EVIDENCE_CAP:
        notes.append(f"cut: {len(kept) - EVIDENCE_CAP} evidence entries not stored")
        kept = kept[:EVIDENCE_CAP]
    if hid:
        notes.append("--evidence: invisible or control characters were removed")
    if cut:
        notes.append(f"cut: an --evidence entry is longer than {TEXT_CAP} characters")
    return kept, notes


def run_answer(library, root, ident, answer_text, by, date, evidence, confidence, by_model):
    try:
        return _answer(library, root, ident, answer_text, by, date, evidence, confidence, by_model)
    except Refuse as refusal:
        return _failure("answer", library, refusal)


def _answer(library, root, ident, answer_text, by, date, evidence, confidence, by_model):
    _date(date)
    if confidence is not None and confidence not in CONFIDENCES:
        raise Refuse("bad-input", f"confidence must be one of: {', '.join(CONFIDENCES)}")
    text_line, text_hid, text_cut = _line(answer_text, "--text", True)
    by_line, by_hid, by_cut = _line(by, "--by", True)
    kept, ev_notes = _evidence(evidence or [])
    question = _question(library, ident, root)
    _folder_check(library, root, "answer")
    shown, notes = view.Shown(), list(ev_notes)
    defaults, gaps = [], []
    if confidence is None:
        defaults.append(DEFAULT_ROWS["confidence_model"] if by_model else DEFAULT_ROWS["confidence"])
        confidence = "low" if by_model else DEFAULT_CONFIDENCE
    if not kept:
        gaps.append(GAP["evidence"])
    for label, hid in (("text", text_hid), ("by", by_hid)):
        if hid:
            gaps.append(f"{label}: invisible or control characters were removed")
    if text_cut:
        gaps.append("cut: text is longer than 1000 characters")
    record = {"schema": KINDS["answer"][1], "id": None, "question": question.id, "question_sha256": question.sha256,
              "text": text_line, "by": by_line, "by_model": bool(by_model), "date": date, "evidence": kept,
              "confidence": confidence, "defaults": defaults, "gap_notes": gaps}
    if question.id in library.derived.superseded:
        notes.append(f"{question.id} is replaced by {', '.join(library.derived.replaced_by[question.id])}: this answer "
                     "counts for nothing")
    record, written = _commit(library, root, "answer", record)
    notes.append("suggested: this answer counts for nothing until a person accepts it" +
                 (" (a model drafted it)" if by_model else ""))
    notes += _hidden_notes([("--text", text_hid), ("--by", by_hid)]) + _cut_notes([("--text", text_cut), ("--by", by_cut)])
    _dry(root, notes)
    after = _state_after(library, "answer", record)[question.id]
    data = {"written": written, "id": record["id"], "question": question.id, "question_sha256": question.sha256,
            "answer_status": "suggested", "by_model": bool(by_model), "confidence": confidence,
            "by": shown.line(by, f"by of {record['id']}"), "date": date,
            "evidence": shown.lines(kept, f"evidence of {record['id']}"), "question_state": after}
    data["text"] = (f"{record['id']} {'written' if written else 'would be written'}: a suggested answer to {question.id}: "
                    "it is a claim until a person accepts it")
    return _finish("answer", library, data, notes, shown, text_cut or by_cut or bool(ev_notes and any(
        n.startswith("cut:") for n in ev_notes)))


# ---- accept and reject -----------------------------------------------------------------------------------------------------

def run_decide(library, root, word, ident, by, date, reason, answer_id, overlay=None):
    try:
        return _decide(library, root, word, ident, by, date, reason, answer_id, overlay)
    except Refuse as refusal:
        return _failure(word, library, refusal)


def _decide(library, root, word, ident, by, date, reason, answer_id, overlay):
    _date(date)
    by_line, by_hid, by_cut = _line(by, "--by", True)
    if overlay is not None and not overlay.may_decide(by_line, by_hid):
        raise Refuse("rejected", "--by is not one of the people the private folder's deciders list names, so no decision is "
                     "written (it is a list of names, and each is still only a claim written in a file)")
    reason_line, reason_hid, reason_cut = (None, False, False)
    if word == "reject" or reason is not None:
        reason_line, reason_hid, reason_cut = _line(reason, "--reason", word == "reject")
    question = _question(library, ident, root)
    derived = library.derived
    _folder_check(library, root, "decision")
    fresh = derived.fresh_answers(question.id)
    shown, notes = view.Shown(), []
    superseded = question.id in derived.superseded
    if answer_id is not None:
        chosen = [a for a in fresh if a.id == answer_id]
        if not chosen:
            near = difflib.get_close_matches(str(answer_id), [a.id for a in fresh], n=3, cutoff=0.4)
            raise Refuse("unknown-id", f"{text.safe_id(answer_id)} is not a current answer to {question.id}"
                         + (f"; its current answers: {', '.join(near)}" if near else ""), nearest=near)
        answer = chosen[0]
    elif fresh:
        answer = max(fresh, key=lambda a: a.number)
    else:
        stale = derived.stale_answers(question.id)
        raise Refuse("rejected", f"{question.id} has no current answer to {word}" + (
            f": {', '.join(stale)} was written against a different version of the question" if stale else ""))
    if word == "accept" and superseded:
        raise Refuse("rejected", f"{question.id} is replaced by {', '.join(derived.replaced_by[question.id])}: a decision on "
                     "it counts for nothing, so none is written; decide the one that replaces it")
    if superseded:
        notes.append(f"{question.id} is replaced by {', '.join(derived.replaced_by[question.id])}: this decision counts for "
                     "nothing")
    best = derived.winner.get(answer.id)
    if best is not None and best.fields["decision"] == word and not superseded:
        notes += [NOTES["stated"], f"unchanged: {best.id} already states {word} of {answer.id}, so nothing is written"]
        data = {"written": False, "unchanged": True, "id": best.id, "question": question.id, "answer": answer.id,
                "answer_sha256": answer.sha256, "decision": word, "word": STATED[word], "counts": True,
                "question_state": derived.state[question.id], "stated": True}
        data["text"] = (f"{best.id} already states {STATED[word]} for {answer.id}: this decision is a claim written in a file, "
                        "not an authenticated record")
        return _finish(word, library, data, notes, shown, False)
    record = {"schema": KINDS["decision"][1], "id": None, "question": question.id, "answer": answer.id,
              "answer_sha256": answer.sha256, "decision": word, "by": by_line, "date": date, "reason": reason_line}
    record, written = _commit(library, root, "decision", record)
    number = int(record["id"][4:])
    counts = not superseded and (best is None or (date, number) > (best.fields["date"], best.number))
    after = _state_after(library, "decision", record)[question.id]
    notes.insert(0, NOTES["stated"])
    if not superseded and best is not None:
        if counts:
            notes.append(f"{best.id} ({STATED[best.fields['decision']]}) was written before: this later decision counts "
                         "instead, by the later date (equal dates: the higher number)")
        else:
            notes.append(f"{best.id} ({STATED[best.fields['decision']]}) has a later date and still counts: this decision is "
                         "outweighed")
    if overlay is not None and overlay.deciders is not None:
        notes.append("--by is named in the private folder's deciders list; it is still a claim written in a file, not an "
                     "authenticated record")
    if answer.fields["by_model"]:
        notes.append(f"{answer.id} was drafted by a model: this decision is a person's claim that it is right")
    notes += _hidden_notes([("--by", by_hid), ("--reason", reason_hid)]) + _cut_notes([("--by", by_cut),
                                                                                       ("--reason", reason_cut)])
    _dry(root, notes)
    data = {"written": written, "unchanged": False, "id": record["id"], "question": question.id, "answer": answer.id,
            "answer_sha256": answer.sha256, "decision": word, "word": STATED[word], "counts": counts,
            "question_state": after, "by": shown.line(by, f"by of {record['id']}"), "date": date,
            "reason": None if reason_line is None else shown.line(reason, f"reason of {record['id']}"), "stated": True}
    data["text"] = (f"{record['id']} {'written' if written else 'would be written'}: {STATED[word]} for {answer.id}: this "
                    f"decision is a claim written in a file, not an authenticated record\nquestion state: {after}")
    return _finish(word, library, data, notes, shown, by_cut or reason_cut)
