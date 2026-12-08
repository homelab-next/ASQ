"""Catalogue snapshots (design 4.6): one library's `catalogue --json` output (`library-catalogue/1`), read as HOSTILE data.

The schema is checked first and the library must be a plain token. Only `library`, `version`, `content_sha256` and each item's
`id` and `sha256` are used; nothing else in the file is kept, so no text of it is ever shown. The hash must be the hash of the
content (contract part 9), so a hand-edited snapshot is not believed. A file larger than SNAPSHOT_BYTES, or an item list longer
than SNAPSHOT_IDS_CAP, is cut and counted. A snapshot that cannot be read is named in the notes, counts as not supplied, and
makes the answer served incomplete (exit 3). An item whose ID could never be named in a lesson (a character outside
`A-Z a-z 0-9 . _ : @ -`, so a look-alike letter too), whose hash is not a sha256, or that two items share, is skipped and
counted: an ID is only ever matched exactly.
"""

import json
import os
import re

from . import text
from .canon import sha256
from .files import Unreadable, read_file
from .model import INTAKE_FILES_CAP, NOTE_CAP, SNAPSHOT_BYTES, SNAPSHOT_IDS_CAP
from .store import HEX

ID = re.compile(r"[A-Za-z0-9._:@-]{1,100}")
SCHEMA = "library-catalogue/1"
NOT_KNOWN = "staleness not known: no catalogue snapshot was supplied, so this checked question is not shown as fresh"
PIECES = re.compile(r"[^A-Za-z0-9._:@-]+")


def split_reference(entry):
    """(the token part, the id part) of a `blocks` entry: split at the first `:`; (None, None) where there is none."""
    token, colon, rest = entry.partition(":")
    return (token, rest) if colon else (None, None)


def matches(snapshot, entry):
    """The distinct item IDs of the snapshot an entry names: the pieces of the part after the first `:`, split at every
    character that is not one of `A-Z a-z 0-9 . _ : @ -`, one trailing `.` stripped, each equal to an item ID exactly."""
    _, rest = split_reference(entry)
    if rest is None:
        return []
    found = []
    for piece in PIECES.split(rest):
        piece = piece[:-1] if piece.endswith(".") else piece
        if piece in snapshot.ids and piece not in found:
            found.append(piece)
    return found


class Snapshot:
    def __init__(self, library, version, content_sha256, ids, cut, skipped):
        self.library, self.version, self.content_sha256 = library, version, content_sha256
        self.ids, self.cut, self.skipped = ids, cut, skipped


def _no_constant(name):
    raise ValueError("a constant")


def _pairs(pairs):
    found = dict(pairs)
    if len(found) != len(pairs):
        raise ValueError("a key twice")
    return found


def read(path):
    """The Snapshot in a file, or Unreadable (its message is the reason that is said)."""
    raw = read_file(path, SNAPSHOT_BYTES)
    try:
        document = json.loads(raw.decode("utf-8"), object_pairs_hook=_pairs, parse_constant=_no_constant)
    except (ValueError, RecursionError):      # not UTF-8, not JSON, a key twice, NaN, too deep (a huge number is a ValueError)
        raise Unreadable("is not JSON") from None
    if not isinstance(document, dict):
        raise Unreadable("is not an object")
    if document.get("schema") != SCHEMA:
        raise Unreadable(f"does not say schema = \"{SCHEMA}\"")
    library, version, digest = document.get("library"), document.get("version"), document.get("content_sha256")
    if not isinstance(library, str) or not text.TOKEN.fullmatch(library):
        raise Unreadable("names a library that is not a plain token")
    if not isinstance(version, str) or not version.strip() or text.one_line(version, 100)[0] != version or len(version) > 100:
        raise Unreadable("holds no version as one short line of text")
    if not isinstance(digest, str) or not HEX.fullmatch(digest):
        raise Unreadable("holds a content_sha256 that is not a sha256")
    items = document.get("items")
    if not isinstance(items, list):
        raise Unreadable("holds no list of items")
    try:
        if sha256({k: v for k, v in document.items() if k not in ("content_sha256", "taken")}) != digest:
            raise Unreadable("holds a content_sha256 that is not the hash of its content")
    except (ValueError, RecursionError):
        raise Unreadable("cannot be hashed") from None
    cut = max(0, len(items) - SNAPSHOT_IDS_CAP)
    seen, twice, skipped = {}, set(), 0
    for row in items[:SNAPSHOT_IDS_CAP]:
        ident = row.get("id") if isinstance(row, dict) else None
        digest_of = row.get("sha256") if isinstance(row, dict) else None
        if not (isinstance(ident, str) and ID.fullmatch(ident) and isinstance(digest_of, str) and HEX.fullmatch(digest_of)):
            skipped += 1
        elif ident in seen:
            twice.add(ident)
            skipped += 1
        else:
            seen[ident] = digest_of
    for ident in twice:       # an ID that two items hold cannot be matched to one of them: neither is used
        del seen[ident]
        skipped += 1
    return Snapshot(library, version, document["content_sha256"], seen, cut, skipped)


class Snapshots:
    """The snapshots supplied on one command line: by library, the notes about them, whether any of it is a problem."""

    def __init__(self):
        self.by_library, self.notes, self.problem, self.cut, self.supplied = {}, [], False, False, False
        self.labels = set()       # the libraries the command line named a snapshot for, usable or not: the overlay never fills one

    def get(self, library):
        return self.by_library.get(text.fold(library)) if isinstance(library, str) else None

    def staleness(self, question):
        """(`fresh`, `stale`, `not-known` or `not-applicable`, the note that says it or None) of a question's fields: a
        checked reference is stale when the snapshot holds its item with another hash, or no longer holds it (design 2.7).
        With several checked references the worst one gives the word and the notes are joined."""
        rows = [row for row in question["block_checks"] if row["checked"]]
        if not rows:
            return "not-applicable", None
        order, worst, said = {"fresh": 0, "not-known": 1, "stale": 2}, "fresh", []
        for row in rows:
            word, note = self._staleness_of(row)
            if order[word] > order[worst]:
                worst = word
            if note and note not in said:
                said.append(note)
        return worst, "; ".join(said) or None

    def _staleness_of(self, row):
        found = self.get(row["catalogue"]["library"])
        label = text.safe_id(row["catalogue"]["library"])
        if found is None:
            return "not-known", NOT_KNOWN
        ids = matches(found, row["ref"])
        if not ids:
            if found.cut or found.skipped:
                return "not-known", (f"staleness not known: the {label} snapshot was cut or has items left out, so a missing "
                                     "item is not proof")
            return "stale", f"stale: the item is no longer in the {label} catalogue"
        if len(ids) > 1:
            return "stale", f"stale: the reference now names {len(ids)} items of the {label} catalogue: a person must choose"
        if found.ids[ids[0]] != row["item_sha256"]:
            return "stale", "stale: the target content has changed since this question was written"
        return "fresh", None


def _name(path):
    return text.shown(os.path.basename(os.fspath(path).rstrip("/")) or "?", 100)[0]


def load(paths):
    """The Snapshots of the files named. Nothing is refused: a file that cannot be read is a note and a problem."""
    found = Snapshots()
    found.supplied = bool(paths)
    held = {}
    if len(paths) > INTAKE_FILES_CAP:
        found.notes.append(f"cut: {len(paths) - INTAKE_FILES_CAP} catalogue files not processed")
        found.problem = found.cut = True
    for position, path in enumerate(paths[:INTAKE_FILES_CAP], 1):
        try:
            one = read(path)
        except Unreadable as bad:
            found.notes.append(f"catalogue {position} ({_name(path)}): {bad}")
            found.problem = True
            continue
        label = text.fold(one.library)
        held.setdefault(label, []).append((position, path, one))
        found.labels.add(label)
    for label, many in held.items():
        if len(many) > 1:
            found.notes.append(f"two snapshots for {text.safe_id(label)} were given ({many[0][0]} and {many[1][0]}"
                               + (f" and {len(many) - 2} more" if len(many) > 2 else "") + "): none of them is used")
            found.problem = True
            continue
        position, path, one = many[0]
        found.by_library[label] = one
        if one.cut:
            found.notes.append(f"cut: catalogue {position} ({_name(path)}): {one.cut} item IDs were not read "
                               f"(the cap is {SNAPSHOT_IDS_CAP})")
            found.problem = found.cut = True
        if one.skipped:
            found.notes.append(f"catalogue {position} ({_name(path)}): {one.skipped} "
                               f"{'item' if one.skipped == 1 else 'items'} not usable and left out")
            found.problem = True
    if len(found.notes) > NOTE_CAP:
        rest = len(found.notes) - NOTE_CAP
        found.notes = found.notes[:NOTE_CAP] + [f"and {rest} more notes about the catalogues"]
    return found
