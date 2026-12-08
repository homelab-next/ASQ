"""One record as it may be shown: every text from a record is read as one printable line, with limits, and then screened
(design 7.1, 7.2). The sections of an item, its title, its status line and its safe form are made here; nothing else reads a
record's text for showing.
"""

from . import text
from .model import KIND_ORDER, LIST_CAP, TEXT_CAP

TITLES = {"summary": "Summary", "question": "Question", "why": "Why it matters", "blocks": "What it blocks",
          "gaps": "Gaps and defaults", "answer": "Answer", "evidence": "Evidence", "reason": "Reason"}
SECTIONS = {
    "question": ("summary", "question", "why", "blocks", "gaps"),
    "assignment": ("summary",),
    "answer": ("summary", "answer", "evidence", "gaps"),
    "decision": ("summary", "reason"),
}
ACTION_EFFECT = "read-only"


class Shown:
    """Reads texts as lines and keeps the notes that say what was cut. A note is said once."""

    def __init__(self):
        self.notes = []

    def note(self, said):
        if said not in self.notes:
            self.notes.append(said)

    def line(self, value, label, cap=TEXT_CAP):
        line, cut, withheld = text.shown_class(value, cap)
        if cut:
            self.note(f"cut: {label} is longer than {cap} characters")
        if withheld:
            self.note(f"withheld: {label} ({withheld})")
        return line

    def lines(self, values, label, cap=TEXT_CAP):
        """The entries of a list, each one line; no more than LIST_CAP of them."""
        if len(values) > LIST_CAP:
            self.note(f"cut: {label} has {len(values)} entries; {LIST_CAP} are shown")
        return [self.line(value, label, cap) for value in values[:LIST_CAP]]

    def value(self, value, label):
        """A field's value in a form that holds only lines, whole numbers, booleans and nothing."""
        if isinstance(value, str):
            return self.line(value, label)
        if isinstance(value, list):
            if len(value) > LIST_CAP:
                self.note(f"cut: {label} has {len(value)} entries; {LIST_CAP} are shown")
            return [self.value(inner, label) for inner in value[:LIST_CAP]]
        if isinstance(value, dict):
            return {self.line(key, label, 100): self.value(inner, label) for key, inner in sorted(value.items())}
        return value


def _yes(flag):
    return "yes" if flag else "no"


def title(record, shown):
    f = record.fields
    label = f"the title of {record.id}"
    if record.kind == "question":
        return shown.line(f["text"], label) or "(no text)"
    if record.kind == "assignment":
        return f"{shown.line(f['question'], label, 100)} asked of {shown.line(f['to'], label, 100) or 'no one'}"
    if record.kind == "answer":
        return shown.line(f["text"], label) or "(no text)"
    return f"{f['decision'] or 'an unknown decision'} of {shown.line(f['answer'], label, 100)}"


def _gaps(out, say, f, ident, shown):
    for key, name in (("gap_notes", "gap"), ("defaults", "default")):
        for item in shown.lines(f[key], f"{key} of {ident}"):
            out.setdefault("gaps", []).append(f"{name}: {item}")


def sections(record, derived, shown):
    """{section name: the lines of it} for the sections the record has something under, in the order of SECTIONS."""
    f, ident = record.fields, record.id
    out = {}

    def say(name, key, value, cap=TEXT_CAP):
        out.setdefault(name, []).append(f"{key}: {shown.line(value, f'{key} of {ident}', cap)}")

    if record.kind == "question":
        for key in ("kind", "priority"):
            say("summary", key, f[key])
        say("summary", "asked-by", f["asked-by"] or "")
        say("summary", "answerable-by", f["answerable-by"] or "")
        say("summary", "due", f["due"] or "")
        say("summary", "triage", f["triage"] or "")
        say("summary", "created", f["created"])
        if f["replaces"]:
            say("summary", "replaces", f["replaces"])
        checked = sum(1 for row in f["block_checks"] if row["checked"])
        say("summary", "blocks_checked", f"{checked} of {len(f['block_checks'])}" if f["block_checks"] else "no")
        say("summary", "state", derived.state[ident])
        if f["text"]:
            out["question"] = [shown.line(f["text"], f"text of {ident}")]
        if f["why"]:
            out["why"] = [shown.line(f["why"], f"why of {ident}")]
        for item in shown.lines(f["blocks"], f"blocks of {ident}"):
            out.setdefault("blocks", []).append(item)
        for row in f["block_checks"]:
            if row["checked"]:
                c = row["catalogue"]
                out.setdefault("blocks", []).append(
                    f"checked against: {shown.line(c['library'], f'catalogue of {ident}', 100)} "
                    f"{shown.line(c['version'], f'catalogue of {ident}', 100)}; catalogue_sha256: {c['content_sha256']}; "
                    f"item_sha256: {row['item_sha256']}")
            elif row["reason"]:
                out.setdefault("blocks", []).append(f"not checked: {shown.line(row['reason'], f'blocks of {ident}')}")
        _gaps(out, say, f, ident, shown)
    elif record.kind == "assignment":
        for key in ("question", "to", "by", "date"):
            say("summary", key, f[key])
        say("summary", "due", f["due"] or "")
        say("summary", "fresh", _yes(derived.assignment_fresh.get(ident, False)))
    elif record.kind == "answer":
        for key in ("question", "by"):
            say("summary", key, f[key])
        say("summary", "by_model", _yes(f["by_model"]))
        say("summary", "date", f["date"])
        say("summary", "confidence", f["confidence"])
        say("summary", "status", derived.answer_status(record))
        say("summary", "fresh", _yes(derived.answer_fresh.get(ident, False)))
        if f["text"]:
            out["answer"] = [shown.line(f["text"], f"text of {ident}")]
        for item in shown.lines(f["evidence"], f"evidence of {ident}"):
            out.setdefault("evidence", []).append(item)
        _gaps(out, say, f, ident, shown)
    else:
        for key in ("question", "answer", "decision", "by", "date"):
            say("summary", key, f[key])
        say("summary", "standing", derived.standing[ident])
        if f["reason"]:
            out["reason"] = [shown.line(f["reason"], f"reason of {ident}")]
    return {name: out[name] for name in SECTIONS[record.kind] if name in out}


def safe_record(record, derived, shown):
    """The record as a form that holds only lines, numbers and booleans, with its computed words beside it."""
    fields = {key: shown.value(value, f"{key} of {record.id}") for key, value in sorted(record.fields.items())}
    fields["id"] = record.id
    return fields


def state_of(record, derived):
    return derived.state[record.id] if record.kind == "question" else None


def status_line(record, derived):
    word = derived.trust(record)
    state = state_of(record, derived)
    if state is not None:
        return f"status: {word}; state: {state}"
    if record.kind == "decision":
        return f"status: {word}; standing: {derived.standing[record.id]}"
    return f"status: {word}"


def order(records):
    """Records of any kinds in the order questions, assignments, answers, decisions, each by number."""
    return sorted(records, key=lambda r: (KIND_ORDER.index(r.kind), r.number))
