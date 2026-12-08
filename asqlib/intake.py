"""Intake (design 2): `asq ask` (a person's arguments) and `asq collect FILE...` (`asq-ask/1` hand-off files, TOML or JSON),
read as HOSTILE input and stored as `asq-question/1` records.

Nothing in a file is trusted. Each field is read by its own closed rule: a field of the wrong type, missing, odd or too long is
a gap note or a default (design 2.4), never a refusal and never a traceback. A file is left out only when it cannot be read as
an `asq-ask/1` hand-off: it is not valid TOML or JSON, it is not a table, or it does not say `schema = "asq-ask/1"` (design 2.3),
and when it cannot be read at all (too large, a link, not a regular file, not there). Each such file is named with its reason.
Duplicates are found by (kind, folded text, sorted blocks) and not stored. IDs are the highest number plus one, in the order of
the sorted file names. A record is written once, whole, never over another (asqlib.write); the folder as it would be goes
through `checkhook.check_before_write` first.

The library reads the files it is given and writes its own records under the data folder, and nothing else.
"""

import json
import os
import tomllib

from . import contract, text, write
from .canon import dumps, sha256
from .files import Unreadable, read_file
from .model import (ASK_SCHEMA, BLOCK_DEFAULT, BLOCK_GAP, BLOCK_REASON, BLOCKS_CAP, DEFAULT_PRIORITY, DEFAULT_ROWS, GAP, GAP_FIELD,
                    GAP_NOTES_CAP, INTAKE_FILES_CAP, INTAKE_ROWS_CAP, KINDS, KINDS_OF_QUESTION, LIST_CAP, NOTE_CAP, OTHER,
                    PRIORITIES, ROWS_CAP, STANDING_DUE, TEXT_CAP, TRIAGES, ROW_KEYS)
from .serve import NO_EXPIRY
from .snapshot import matches, split_reference
from .store import HEX

UNKNOWN_SHOWN = 5


def _pairs(pairs):
    found = dict(pairs)
    if len(found) != len(pairs):
        raise ValueError("a key twice")
    return found


def _no_constant(name):
    raise ValueError("a constant")


def parse(raw):
    """The table of an asq-ask/1 file, or Unreadable (the three unreadable cases of design 2.3). JSON or TOML."""
    try:
        said = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise Unreadable("is not valid TOML or JSON") from None
    document = None
    try:
        document = json.loads(said, object_pairs_hook=_pairs, parse_constant=_no_constant)
    except (ValueError, RecursionError):
        try:
            document = tomllib.loads(said)
        except (ValueError, RecursionError, OverflowError):
            raise Unreadable("is not valid TOML or JSON") from None
    if not isinstance(document, dict):
        raise Unreadable("is not a table")
    schema = document.get("schema")
    if not isinstance(schema, str) or schema != ASK_SCHEMA:
        raise Unreadable(f"does not say schema = \"{ASK_SCHEMA}\"")
    return document


class Reading:
    """One question row read field by field into the fields of a question, with the gap notes, defaults and cuts."""

    def __init__(self, row, snaps, stored_texts=None):
        self.row, self.gaps, self.cuts, self.defaults = row, [], [], []
        f = {}
        kind = self.text("kind")
        if kind is None:
            f["kind"] = OTHER
            self.gaps.append(GAP["kind_missing"])
        else:
            known = [k for k in KINDS_OF_QUESTION if k.casefold() == text.fold(kind)]
            f["kind"] = known[0] if known else OTHER
            if not known:
                self.gaps.append(GAP["kind_unknown"])
        f["text"] = self.text("text") or ""
        why = self.text("why")
        if not f["text"] and why and "text" not in row:
            f["text"] = why
            self.defaults.append(DEFAULT_ROWS["text_from_why"])
        elif not f["text"]:
            self.gaps.append(GAP["text"])
        f["asked-by"] = self.text("asked-by")
        if f["asked-by"] is None:
            self.gaps.append(GAP["asked_by"])
        f["answerable-by"] = self.text("answerable-by")
        f["why"] = why or ""
        if not why:
            self.gaps.append(GAP["why"])
        f["blocks"], extra = self.blocks()
        f["priority"] = self.priority()
        f["due"] = self.due()
        f["triage"] = self.triage()
        self.unknown_keys()
        self.fields = f
        self.rows_gaps, self.rows_defaults = [], []
        self.check_blocks(snaps)
        self.dup_key = sha256({"kind": f["kind"], "text": text.fold(f["text"]), "blocks": sorted(f["blocks"])})

    # ---- one field at a time -----------------------------------------------------------------------------------------

    def text(self, field):
        """One line of a text field; None where it is absent, null, not a text, or empty after the reading."""
        if field not in self.row or self.row[field] is None:
            return None
        value = self.row[field]
        if not isinstance(value, str):
            self.gaps.append(GAP_FIELD["not_text"].format(f=field))
            return None
        line, cut = text.one_line(value)
        if text.hides(value):
            self.gaps.append(GAP_FIELD["invisible"].format(f=field))
        if cut:
            self.gaps.append(GAP_FIELD["cut_text"].format(f=field))
            self.cuts.append(field)
        return line or None

    def priority(self):
        value = self.row.get("priority")
        if "priority" not in self.row or value is None:
            self.defaults.append(DEFAULT_ROWS["priority"])
            return DEFAULT_PRIORITY
        word = text.fold(value) if isinstance(value, str) else None
        if word in PRIORITIES:
            return word
        self.gaps.append(GAP["priority_unknown"])
        self.defaults.append(DEFAULT_ROWS["priority"])
        return DEFAULT_PRIORITY

    def due(self):
        value = self.row.get("due")
        if "due" not in self.row or value is None:
            return None
        if isinstance(value, str) and value == STANDING_DUE:
            return STANDING_DUE
        if isinstance(value, str) and text.is_date(value):
            return value
        if hasattr(value, "isoformat") and not isinstance(value, str):     # a TOML date: the date, written as one
            iso = value.isoformat()[:10]
            if len(value.isoformat()) == 10 and text.is_date(iso):
                return iso
        self.gaps.append(GAP["due_bad"])
        return None

    def triage(self):
        value = self.row.get("triage")
        if "triage" not in self.row or value is None:
            return None
        word = text.fold(value) if isinstance(value, str) else None
        if word in TRIAGES:
            return word
        self.gaps.append(GAP["triage_bad"])
        return None

    def blocks(self):
        if "blocks" not in self.row or self.row["blocks"] is None:
            return [], 0
        entries = self.row["blocks"]
        if not isinstance(entries, list):
            self.gaps.append(GAP_FIELD["not_list"].format(f="blocks"))
            return [], 0
        kept, dropped, hid, cut = [], 0, False, False
        for entry in entries:
            if not isinstance(entry, str):
                dropped += 1
                continue
            line, was_cut = text.one_line(entry)
            hid = hid or text.hides(entry)
            cut = cut or was_cut
            if line:
                kept.append(line)
            else:
                dropped += 1
        if dropped:
            self.gaps.append(GAP_FIELD["bad_entries"].format(f="blocks"))
        if hid:
            self.gaps.append(GAP_FIELD["invisible"].format(f="blocks"))
        if cut:
            self.gaps.append(f"cut: an entry of blocks is longer than {TEXT_CAP} characters")
            self.cuts.append("blocks")
        left = max(0, len(kept) - BLOCKS_CAP)
        if left:
            self.gaps.append(f"cut: {left} blocks not stored")
            self.cuts.append("blocks")
            kept = kept[:BLOCKS_CAP]
        return kept, left

    def unknown_keys(self):
        extra = sorted(key for key in self.row if key not in ROW_KEYS)
        if extra:
            names = ", ".join(text.one_line(str(key), 40)[0] for key in extra[:UNKNOWN_SHOWN])
            if len(extra) > UNKNOWN_SHOWN:
                names += f" and {len(extra) - UNKNOWN_SHOWN} more"
            self.gaps.append(f"{len(extra)} unknown {'key' if len(extra) == 1 else 'keys'} ignored: {names}")

    # ---- the `blocks` reference check against catalogue snapshots (design 2.7) ------------------------------------------

    def check_blocks(self, snaps):
        """One row of `block_checks` for each `blocks` entry (design 2.7), and the gap notes and defaults rows they bring."""
        f = self.fields
        f["block_checks"] = []
        gaps, defaults = [], []
        for entry in f["blocks"]:
            row = {"ref": entry, "checked": False, "catalogue": None, "item_sha256": None, "reason": None}
            f["block_checks"].append(row)
            token, _ = split_reference(entry)
            if token is None:
                defaults.append(BLOCK_DEFAULT["no_reference"])
                row["reason"] = BLOCK_REASON["no_reference"]
                continue
            label = text.safe_id(token)
            snap = snaps.get(token)
            if snap is None:
                defaults.append(BLOCK_DEFAULT["no_snapshot"].format(t=label))
                row["reason"] = BLOCK_REASON["no_snapshot"].format(t=label)
                continue
            ids = matches(snap, entry)
            if len(ids) == 1:
                row.update(checked=True, item_sha256=snap.ids[ids[0]],
                           catalogue={"library": snap.library, "version": snap.version,
                                      "content_sha256": snap.content_sha256})
            elif not ids:
                gaps.append(BLOCK_GAP["none"].format(t=label))
                row["reason"] = gaps[-1]
            else:
                gaps.append(BLOCK_GAP["many"].format(t=label, n=len(ids)))
                row["reason"] = gaps[-1]
        self.rows_gaps, self.rows_defaults = list(dict.fromkeys(gaps)), list(dict.fromkeys(defaults))

    def kept_gaps(self):
        """(the gap notes a question holds, how many were dropped by the cap)."""
        every = self.gaps + self.rows_gaps
        return every[:GAP_NOTES_CAP], max(0, len(every) - GAP_NOTES_CAP)


def seal(record):
    """Put the question's hash in it: the SHA-256 of the sixteen other fields (design 1.1). Done again when a field changes."""
    record["content_hash"] = sha256({k: v for k, v in record.items() if k != "content_hash"})
    return record


def question(reading, ident, replaces, date):
    """The asq-question/1 record."""
    gaps, _ = reading.kept_gaps()
    f = reading.fields
    record = {"schema": KINDS["question"][1], "id": ident, "kind": f["kind"], "text": f["text"], "asked-by": f["asked-by"],
            "answerable-by": f["answerable-by"], "why": f["why"], "blocks": f["blocks"], "priority": f["priority"],
            "due": f["due"], "triage": f["triage"], "replaces": replaces,
            "defaults": reading.defaults + reading.rows_defaults, "gap_notes": gaps, "created": date,
            "block_checks": f["block_checks"]}
    return seal(record)


def _name(path):
    base = os.path.basename(os.fspath(path).rstrip("/")) or "?"
    return text.shown_class(base, 100)


def _name_key(path):
    return os.path.basename(os.fspath(path).rstrip("/"))


def _more(notes):
    if len(notes) <= NOTE_CAP:
        return notes
    return notes[:NOTE_CAP] + [f"and {len(notes) - NOTE_CAP} more notes"]


def _replaces(value, library, taken, gaps):
    """(the replaces the stored question holds, noted in gaps): a row's `replaces` that is not usable is read as none."""
    if value is None:
        return None
    line = text.one_line(value)[0] if isinstance(value, str) else ""
    if not text.record_id("ASQ").fullmatch(line) or line not in library.store.records["question"]:
        gaps.append(GAP["replaces_bad"])
        return None
    if line in library.derived.superseded or line in taken:
        gaps.append(GAP["replaces_taken"])
        return None
    taken.add(line)
    return line


def _plan_rows(library, rows, snaps, date, number, seen, notes, label):
    """Read each (position, row) into a planned question; (planned, results, cut). `seen` maps content hashes to IDs."""
    plan, results, cut = [], [], False
    taken = set()
    for position, row in rows:
        result = {"n": position, "file": label, "result": None, "id": None, "of": None, "gaps": 0}
        results.append(result)
        reading = Reading(row, snaps)
        replaces_gaps = []
        replaces = _replaces(row.get("replaces"), library, taken, replaces_gaps) if "replaces" in row else None
        reading.gaps += replaces_gaps
        gaps, dropped = reading.kept_gaps()
        result["gaps"] = len(gaps)
        if reading.cuts or dropped:
            cut = True
            what = sorted(set(reading.cuts))
            if dropped:
                what.append(f"{dropped} gap notes")
            notes.append(f"cut: {label} row {position}: {', '.join(what)}")
        if reading.dup_key in seen:
            result.update(result="duplicate", of=seen[reading.dup_key])
            notes.append(f"{label} row {position}: duplicate: content hash matches {seen[reading.dup_key]}, not stored")
            continue
        number += 1
        ident = f"ASQ-{number:04d}"
        result["id"] = ident
        plan.append((result, question(reading, ident, replaces, date)))
        seen[reading.dup_key] = ident
    return plan, results, cut


def _write(root, plan):
    """Write the planned records: (the IDs kept, None) or (those kept, the reason that is said)."""
    kept, folder, top = [], None, max([int(rec["id"][4:]) for _, rec in plan] or [0])
    for result, record in plan:
        while True:
            try:
                if folder is None:
                    folder = write.folder(root, KINDS["question"][0])
                write.once(folder, f"{record['id']}.json", dumps(record))
                break
            except FileExistsError:
                # the number was taken since the folder was read: the next one is highest plus one
                top += 1
                record["id"] = f"ASQ-{top:04d}"
                seal(record)
                result["id"] = record["id"]
            except (OSError, write.FolderError):
                return kept, (f"{record['id']} could not be written, so nothing more was stored; records stored before it "
                              f"are kept: {', '.join(kept) or 'none'}")
        kept.append(record["id"])
    return kept, None


def _refuse(command, code, message, library, problems=(), nearest=()):
    document = contract.failure(command, code, message, problems=list(problems)[:20], nearest=nearest, private=library.private)
    return document, contract.exit_of(document)


def _seen(library):
    seen = {}
    for record in library.store.ordered("question"):
        f = record.fields
        seen.setdefault(sha256({"kind": f["kind"], "text": text.fold(f["text"]), "blocks": sorted(f["blocks"])}), record.id)
    return seen


def _store(library, root, command, plan, results, notes, snaps, cut, extra):
    if root is not None and plan:
        try:
            write.guard(root, [(KINDS["question"][0], f"{rec['id']}.json", dumps(rec)) for _, rec in plan])
        except write.Refused as refused:
            return _refuse(command, "rejected", "the checker refuses what would be stored, so nothing was stored", library,
                           refused.problems)
        kept, failed = _write(root, plan)
        if failed:
            return _refuse(command, "rejected", failed, library)
        for result, record in plan:
            result["result"] = "stored"
    else:
        for result, _ in plan:
            result["result"] = "would-store"
    return None


def run_collect(library, root, files, date, snaps):
    """(the answer, the exit code). root is the data folder to write to, or None: then nothing is written and the IDs are
    those it would take."""
    if not text.is_date(date):
        return _refuse("collect", "bad-input", "date must be a real calendar date written YYYY-MM-DD", library)
    store = library.store
    if root is not None and store.duplicates["question"]:
        return _refuse("collect", "rejected", "two files hold one question ID: nothing is stored until a person removes one "
                       "of them", library)
    ordered = sorted(files, key=lambda path: (_name_key(path), os.fspath(path)))
    left = max(0, len(ordered) - INTAKE_FILES_CAP)
    ordered = ordered[:INTAKE_FILES_CAP]
    seen, number = _seen(library), store.numbers["question"]
    notes, files_out, plan, results, cut = list(snaps.notes), [], [], [], bool(snaps.cut)
    rows_left, budget, rows_out = 0, INTAKE_ROWS_CAP, 0
    for position, path in enumerate(ordered, 1):
        name, _, withheld = _name(path)
        if withheld:
            notes.append(f"withheld: the name of file {position} ({withheld})")
        label = f"file {position} ({name})"
        row = {"n": position, "file": name, "result": None, "rows": 0, "reason": None}
        files_out.append(row)
        try:
            document = parse(read_file(path))
        except Unreadable as bad:
            row.update(result="unreadable", reason=str(bad))
            notes.append(f"{label}: {bad}")
            continue
        extra = sorted(key for key in document if key not in ("schema", "questions"))
        if extra:
            notes.append(f"{label}: {len(extra)} unknown {'key' if len(extra) == 1 else 'keys'} ignored")
        listed = document.get("questions")
        if listed is None:
            listed = []
        if not isinstance(listed, list):
            notes.append(f"{label}: questions is not a list: no question was read")
            row.update(result="no-questions")
            listed = []
        usable = [(n, r) for n, r in enumerate(listed, 1) if isinstance(r, dict)]
        if len(usable) < len(listed):
            notes.append(f"{label}: {len(listed) - len(usable)} rows are not tables and were left out")
            row["left_out"] = len(listed) - len(usable)
            rows_out += len(listed) - len(usable)
        if len(usable) > budget:
            rows_left += len(usable) - budget
            usable = usable[:budget]
        budget -= len(usable)
        row["rows"] = len(usable)
        if not listed or not usable:
            if row["result"] is None:
                row["result"] = "no-questions"
            if not listed and not notes[-1:] == [f"{label}: questions is not a list: no question was read"]:
                notes.append(f"{label}: holds no question rows")
            continue
        made, got, was_cut = _plan_rows(library, usable, snaps, date, number, seen, notes, label)
        number += len(made)
        plan += made
        results += got
        cut = cut or was_cut
        row["result"] = "read"
    readable = [r for r in files_out if r["result"] != "unreadable"]
    unreadable = len(files_out) - len(readable)
    if files_out and not readable:
        problems = _more([f"file {r['n']} ({r['file']}): {r['reason']}" for r in files_out])
        document = contract.failure("collect", "bad-input", "no file could be read as an asq-ask/1 hand-off",
                                    problems=problems, private=library.private,
                                    notes=[n for n in notes if n.startswith("withheld:")])
        return document, contract.exit_of(document)
    refused = _store(library, root, "collect", plan, results, notes, snaps, cut, None)
    if refused is not None:
        return refused
    if left:
        notes.append(f"cut: {left} files not processed")
        cut = True
    if rows_left:
        notes.append(f"cut: {rows_left} question rows not processed")
        cut = True
    if root is None:
        notes.append("nothing was stored: no --data folder was given; the IDs shown are those it would take")
    if not files_out:
        notes.append("no file was given: nothing stored")
    duplicates = len([r for r in results if r["result"] == "duplicate"])
    stored = len(plan)
    data = {"written": root is not None, "stored": stored, "duplicates": duplicates, "unreadable": unreadable,
            "total": len(files_out), "files": files_out[:ROWS_CAP], "questions": results[:ROWS_CAP],
            "more": left + rows_left}
    data["text"] = _text_form(data)
    document = contract.answer("collect", data, notes=_more(notes), cut=cut, private=library.private)
    return document, contract.exit_of(document, bool(unreadable) or bool(rows_out) or cut or snaps.problem
                                      or library.incomplete())


def run_ask(library, root, row, date, snaps, replaces=None):
    """(the answer, the exit code) of one question made from a person's arguments. `row` holds the fields given (a key that
    was not given is absent); `replaces` the question it replaces, or None."""
    if not text.is_date(date):
        return _refuse("ask", "bad-input", "date must be a real calendar date written YYYY-MM-DD", library)
    if "priority" in row and not (isinstance(row["priority"], str) and text.fold(row["priority"]) in PRIORITIES):
        return _refuse("ask", "bad-input", f"priority must be one of: {', '.join(PRIORITIES)}", library)
    if "triage" in row and not (isinstance(row["triage"], str) and text.fold(row["triage"]) in TRIAGES):
        return _refuse("ask", "bad-input", f"triage must be one of: {', '.join(TRIAGES)}", library)
    if "due" in row and not (row["due"] == STANDING_DUE or text.is_date(row["due"])):
        return _refuse("ask", "bad-input", f"due must be a real calendar date written YYYY-MM-DD or the word {STANDING_DUE}",
                       library)
    store = library.store
    if root is not None and store.duplicates["question"]:
        return _refuse("ask", "rejected", "two files hold one question ID: nothing is stored until a person removes one of "
                       "them", library)
    if replaces is not None:
        if replaces not in store.records["question"]:
            near = __import__("difflib").get_close_matches(replaces, [q.id for q in store.ordered("question")], n=3, cutoff=0.5)
            return _refuse("ask", "unknown-id", f"unknown question ID {text.safe_id(replaces)}"
                           + (f"; nearest valid IDs: {', '.join(near)}" if near else ""), library, nearest=near)
        if replaces in library.derived.superseded:
            return _refuse("ask", "rejected", f"{replaces} is already replaced by "
                           f"{', '.join(library.derived.replaced_by[replaces])}: say which of them this question replaces",
                           library)
    notes, seen, number = list(snaps.notes), _seen(library), store.numbers["question"]
    reading_row = dict(row)
    plan, results, cut = _plan_rows(library, [(1, reading_row)], snaps, date, number, seen, notes, "the question")
    if replaces is not None and plan:
        plan[0][1]["replaces"] = replaces
        seal(plan[0][1])
    refused = _store(library, root, "ask", plan, results, notes, snaps, cut, None)
    if refused is not None:
        return refused
    if root is None:
        notes.append("nothing was stored: no --data folder was given; the ID shown is the one it would take")
    result = results[0]
    cut = cut or bool(snaps.cut)
    record = plan[0][1] if plan else None
    data = {"written": root is not None and bool(plan), "result": result["result"], "id": result["id"], "of": result["of"],
            "gaps": result["gaps"], "questions": results}
    if record is not None:
        data["blocks_checked"] = sum(1 for row in record["block_checks"] if row["checked"])
        data["blocks"] = len(record["block_checks"])
        data["state"] = "open"
        notes.append(NO_EXPIRY)      # a state is shown and ask takes no --as-of: expiry is not checked
    verb = {"stored": "stored", "would-store": "would be stored", "duplicate": "is a duplicate of " + str(result["of"])}[
        result["result"]]
    data["text"] = f"{result['id'] or result['of']}: the question {verb}" if result["result"] != "duplicate" else \
        f"the question {verb}: not stored"
    document = contract.answer("ask", data, notes=_more(notes), cut=cut, private=library.private)
    return document, contract.exit_of(document, cut or snaps.problem or library.incomplete())


def _text_form(data):
    lines = [f"{row['n']}  {row['file']}  {row['result']}" + (f"  {row['reason']}" if row["reason"] else "")
             for row in data["files"]]
    lines += [f"  row {q['n']}  {q['result']}" + (f"  {q['id']}" if q["id"] else "") + (f"  of {q['of']}" if q["of"] else "")
              for q in data["questions"]]
    verb = "stored" if data["written"] else "would store"
    lines.append(f"{verb}: {data['stored']}; duplicates: {data['duplicates']}; unreadable: {data['unreadable']}")
    return "\n".join(lines)
