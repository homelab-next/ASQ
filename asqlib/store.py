"""The store: the four kinds of record read from a data folder (design 1.6 to 1.8).

Nothing computed is stored and nothing in a file is trusted: a record is read field by field from a closed list, each field
with its type; a field that is missing or of the wrong type is read as its default and counted; a key that is not in the
list (a `state`, say) is reported and ignored. A file that cannot be read as a record of its kind, and every file of an ID
that two files hold, is left out and counted. A folder is read, never changed; no note holds a path, only a name inside the
data folder.
"""

import datetime
import json
import os
import re

from . import text
from .canon import sha256
from .model import (CONFIDENCES, DECISION_WORDS, FILE_BYTES, FILES_CAP, KIND_ORDER, KINDS, PRIORITIES, STANDING_DUE, TRIAGES)

HEX = re.compile(r"[0-9a-f]{64}")
DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
UNKNOWN_SHOWN = 5

# kind -> [(field, how it is read, default)]; every field is held by a record ASQ wrote
SPECS = {
    "question": [
        ("kind", "text", ""), ("text", "text", ""), ("asked-by", "text?", None), ("answerable-by", "text?", None),
        ("why", "text", ""), ("blocks", "list", []), ("priority", ("word", PRIORITIES), "normal"), ("due", "due", None),
        ("triage", ("word?", TRIAGES), None), ("replaces", "id?", None), ("defaults", "list", []),
        ("gap_notes", "list", []), ("created", "date", ""), ("content_hash", "hex", ""), ("block_checks", "checks", [])],
    "assignment": [
        ("question", "text", ""), ("question_sha256", "hex", ""), ("to", "text", ""), ("by", "text", ""),
        ("date", "date", ""), ("due", "date?", None)],
    "answer": [
        ("question", "text", ""), ("question_sha256", "hex", ""), ("text", "text", ""), ("by", "text", ""),
        ("by_model", "bool", False), ("date", "date", ""), ("evidence", "list", []),
        ("confidence", ("word", CONFIDENCES), "medium"), ("defaults", "list", []), ("gap_notes", "list", [])],
    "decision": [
        ("question", "text", ""), ("answer", "text", ""), ("answer_sha256", "hex", ""),
        ("decision", ("word", DECISION_WORDS), ""), ("by", "text", ""), ("date", "date", ""), ("reason", "text?", None)],
}
RESERVED = ("schema", "id")
# fields a record may lack with no note: the rows of defaults and gap notes
OPTIONAL = (("question", "block_checks"), ("question", "gap_notes"), ("question", "defaults"), ("answer", "gap_notes"), ("answer", "defaults"))
_QUESTION_ID = text.record_id("ASQ")


class DataFolderError(Exception):
    """The data folder itself cannot be read."""


class _Bad(Exception):
    """A file that cannot be read as a record; the message is the reason that is said."""


def _no_constant(name):
    raise _Bad("not JSON")


def _pairs(pairs):
    found = dict(pairs)
    if len(found) != len(pairs):
        raise _Bad("a key appears twice")
    return found


def _is_date(value):
    if not isinstance(value, str) or not DATE.fullmatch(value):
        return False
    try:
        datetime.date.fromisoformat(value)
    except ValueError:
        return False
    return True


def _texts(value):
    return isinstance(value, list) and all(isinstance(item, str) for item in value)


def _read(how, value):
    """(the value as read, whether it was a good one)."""
    if isinstance(how, tuple):
        if how[0] == "word?" and value is None:
            return None, True
        return (value, True) if isinstance(value, str) and value in how[1] else (None, False)
    if how == "text":
        return (value, True) if isinstance(value, str) else (None, False)
    if how == "text?":
        return (value, True) if value is None or isinstance(value, str) else (None, False)
    if how == "hex":
        return (value, True) if isinstance(value, str) and HEX.fullmatch(value) else (None, False)
    if how == "hex?":
        return (value, True) if value is None or (isinstance(value, str) and HEX.fullmatch(value)) else (None, False)
    if how == "date":
        return (value, True) if _is_date(value) else (None, False)
    if how == "bool":
        return (value, True) if isinstance(value, bool) else (None, False)
    if how == "id?":
        return (value, True) if value is None or (isinstance(value, str) and _QUESTION_ID.fullmatch(value)) \
            else (None, False)
    if how == "date?":
        return (value, True) if value is None or _is_date(value) else (None, False)
    if how == "due":
        return (value, True) if value is None or value == STANDING_DUE or _is_date(value) else (None, False)
    if how == "list":
        return (list(value), True) if _texts(value) else (None, False)
    if how == "catalogue":
        return _catalogue(value)
    if how == "checks":
        if not isinstance(value, list) or len(value) > 100:
            return None, False
        rows = []
        for row in value:
            if not (isinstance(row, dict) and isinstance(row.get("ref"), str) and isinstance(row.get("checked"), bool)):
                return None, False
            held, good = _catalogue(row.get("catalogue"))
            item, reason = row.get("item_sha256"), row.get("reason")
            if not (good and (item is None or (isinstance(item, str) and HEX.fullmatch(item)))
                    and (reason is None or isinstance(reason, str))):
                return None, False
            if row["checked"] and (held is None or item is None):     # a claim of a check with nothing to show is not believed
                return None, False
            rows.append({"ref": row["ref"], "checked": row["checked"], "catalogue": held, "item_sha256": item,
                         "reason": reason})
        return rows, True
    raise ValueError(how)


def _catalogue(value):
    if value is None:
        return None, True
    ok = (isinstance(value, dict) and isinstance(value.get("library"), str) and isinstance(value.get("version"), str)
          and isinstance(value.get("content_sha256"), str) and HEX.fullmatch(value["content_sha256"]))
    return ({"library": value["library"], "version": value["version"], "content_sha256": value["content_sha256"]},
            True) if ok else (None, False)


class Record:
    """One stored record: the fields it is read as (never `state`, never anything unknown) and its hash."""

    def __init__(self, kind, id, fields, sha256, file):
        self.kind, self.id, self.fields, self.sha256, self.file = kind, id, fields, sha256, file

    @property
    def number(self):
        return int(self.id.rsplit("-", 1)[1])


class Store:
    def __init__(self):
        self.records = {kind: {} for kind in KIND_ORDER}
        self.notes = []
        # files left out: unreadable, or of an ID that two files hold, or cut
        self.left_out = 0
        self.duplicates = {kind: set() for kind in KIND_ORDER}
        self.numbers = {kind: 0 for kind in KIND_ORDER}

    def ordered(self, kind):
        return sorted(self.records[kind].values(), key=lambda record: record.number)

    def get(self, kind, id):
        return self.records[kind].get(id)

    def find(self, id):
        """The record whose ID this is, whatever its kind, or None."""
        for kind in KIND_ORDER:
            if id in self.records[kind]:
                return self.records[kind][id]
        return None

    def ids(self):
        return [record.id for kind in KIND_ORDER for record in self.ordered(kind)]

    def next_id(self, kind):
        """The highest number there is, in a record or in the name of a file left out, plus one (design 1.7): a gap is kept."""
        prefix = KINDS[kind][2]
        return f"{prefix}-{self.numbers[kind] + 1:04d}"

    def _left_out(self, name, why, count=1):
        self.notes.append(f"left out: {name}: {why}")
        self.left_out += count


def _name(name):
    return text.shown(name, 100)[0]


def _load(path):
    """The parsed document of a file, or _Bad."""
    try:
        if os.path.getsize(path) > FILE_BYTES:
            raise _Bad("too large")
        with open(path, "rb") as handle:
            raw = handle.read(FILE_BYTES + 1)
    except OSError:
        raise _Bad("not readable") from None
    if len(raw) > FILE_BYTES:
        raise _Bad("too large")
    try:
        said = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise _Bad("not UTF-8") from None
    try:
        document = json.loads(said, object_pairs_hook=_pairs, parse_constant=_no_constant)
    except _Bad:
        raise
    except (ValueError, RecursionError):
        raise _Bad("not JSON") from None
    if not isinstance(document, dict):
        raise _Bad("not an object")
    return document


def _record(store, kind, folder, name, document):
    """The record a document is, or _Bad."""
    _, schema, prefix = KINDS[kind]
    known = [field for field, _, _ in SPECS[kind]] + list(RESERVED)
    if document.get("schema") != schema:
        raise _Bad(f"its schema is not {schema}")
    ident = document.get("id")
    if not isinstance(ident, str) or not text.record_id(prefix).fullmatch(ident):
        raise _Bad(f"its id is not an {prefix} id")
    try:
        digest = sha256({key: document[key] for key in known if key in document
                         and not (kind == "question" and key == "content_hash")})
    except (ValueError, RecursionError):
        raise _Bad("it cannot be hashed") from None
    return ident, digest


def _fields(store, kind, ident, document):
    fields = {}
    for field, how, default in SPECS[kind]:
        if field not in document:
            if (kind, field) in OPTIONAL:
                fields[field] = default
                continue
            store.notes.append(f"missing field: {field} of {ident}, read as its default")
            fields[field] = default
            continue
        value, good = _read(how, document[field])
        if good:
            fields[field] = value
        else:
            store.notes.append(f"bad value: {field} of {ident}, read as its default")
            fields[field] = default
    extra = sorted(key for key in document if key not in [f for f, _, _ in SPECS[kind]] + list(RESERVED))
    if extra:
        names = ", ".join(_name(key)[:40] for key in extra[:UNKNOWN_SHOWN])
        if len(extra) > UNKNOWN_SHOWN:
            names += f" and {len(extra) - UNKNOWN_SHOWN} more"
        store.notes.append(f"{len(extra)} unknown {'key' if len(extra) == 1 else 'keys'} in {ident} ignored: {names}")
    return fields


def read(root):
    """The Store of a data folder. DataFolderError where the folder itself cannot be read."""
    if not os.path.isdir(root):
        raise DataFolderError("the data folder cannot be read")
    store = Store()
    for kind in KIND_ORDER:
        folder, _, prefix = KINDS[kind]
        path = os.path.join(root, folder)
        if not os.path.lexists(path):
            continue
        if not os.path.isdir(path) or os.path.islink(path):
            store._left_out(folder, "not a folder")
            continue
        try:
            entries = sorted(os.scandir(path), key=lambda entry: entry.name)
        except OSError:
            store._left_out(folder, "not readable")
            continue
        found = {}
        for number, entry in enumerate(entries):
            if number >= FILES_CAP:
                store.notes.append(f"cut: {len(entries) - FILES_CAP} files not read in {folder}")
                store.left_out += len(entries) - FILES_CAP
                break
            label = f"{folder}/{_name(entry.name)}"
            stem = re.fullmatch(prefix + r"-([0-9]+)(?:\..*)?", entry.name)
            if stem:
                store.numbers[kind] = max(store.numbers[kind], int(stem.group(1)))
            if not entry.is_file(follow_symlinks=False):
                store._left_out(label, "not a regular file")
                continue
            if not entry.name.endswith(".json"):
                store._left_out(label, "not a .json file")
                continue
            try:
                document = _load(entry.path)
                ident, digest = _record(store, kind, folder, entry.name, document)
            except _Bad as bad:
                store._left_out(label, str(bad))
                continue
            store.numbers[kind] = max(store.numbers[kind], int(ident.rsplit("-", 1)[1]))
            found.setdefault(ident, []).append((entry.name, document, digest))
        for ident in sorted(found, key=lambda i: (int(i.rsplit("-", 1)[1]), i)):
            files = found[ident]
            if len(files) > 1:
                count = "two" if len(files) == 2 else str(len(files))
                store.notes.append(f"duplicate id: {ident} appears in {count} files")
                store.left_out += len(files)
                store.duplicates[kind].add(ident)
                continue
            name, document, digest = files[0]
            if name != f"{ident}.json":
                store.notes.append(f"file name differs from its id: {ident} in {folder}/{_name(name)}")
            store.records[kind][ident] = Record(kind, ident, _fields(store, kind, ident, document), digest,
                                                f"{folder}/{name}")
    return store
