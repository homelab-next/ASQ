"""The hand-back (design 6): `asq export --for TOKEN [--as-of D]` makes the `asq-context/1` document of one library's answered
questions. It only prints: ASQ never writes into the private overlay or any library; a person or the host places the file.

What it holds: every question whose `asked-by` is the token and that has at least one current answer, not superseded. For a
question with several answers the one a person accepted (the later of such decisions), else the latest current answer. An
accepted-stated answer is `stated` (a claim written in a file); every other is `suggested`. Texts are screened like every text
shown. `generated` is the `--as-of` date, or null: nothing here reads a clock.
"""

from . import __version__, answer as view, contract, serve, text
from .model import CONTEXT_SCHEMA, NOTES, ROWS_CAP

NOT_GIVEN = "generated is null: no --as-of date was given, and nothing here reads a clock"


def build(library, token):
    """(the asq-context/1 document, the notes, whether it was cut, how many entries were left out)."""
    if not isinstance(token, str) or not text.TOKEN.fullmatch(token):
        raise serve.Refusal("bad-input", "the library must be a plain token: letters, digits and . _ : - (at most 100)")
    shown, derived, rows, notes = view.Shown(), library.derived, [], []
    stale = 0
    for question in library.store.ordered("question"):
        f = question.fields
        if not isinstance(f["asked-by"], str) or text.fold(f["asked-by"]) != text.fold(token):
            continue
        if question.id in derived.superseded:
            continue
        stale += len(derived.stale_answers(question.id))
        fresh = derived.fresh_answers(question.id)
        if not fresh:
            continue
        answer = derived.accepted(question.id) or max(fresh, key=lambda a: a.number)
        a = answer.fields
        label = f"of {question.id}"
        rows.append({
            "id": question.id, "kind": shown.line(f["kind"], f"kind {label}", 100), "text": shown.line(f["text"], f"text {label}"),
            "priority": f["priority"], "state": derived.state[question.id], "answer_id": answer.id,
            "answer": shown.line(a["text"], f"answer {label}"), "answer_status": derived.answer_status(answer),
            "answer_by": shown.line(a["by"], f"answer_by {label}", 200), "answer_date": a["date"],
            "by_model": a["by_model"], "confidence": a["confidence"],
            "evidence": shown.lines(a["evidence"], f"evidence {label}")})
    more = max(0, len(rows) - ROWS_CAP)
    document = {"schema": CONTEXT_SCHEMA, "library": token, "version": __version__, "generated": library.as_of,
                "questions": rows[:ROWS_CAP]}
    if any(r["answer_status"] == "stated" or r["state"] in ("accepted-stated", "rejected-stated") for r in rows[:ROWS_CAP]):
        notes.append(NOTES["stated"])
    if any(r["answer_status"] == "suggested" for r in rows[:ROWS_CAP]):
        notes.append("suggested: an answer no person accepted counts for nothing; it is labelled suggested")
    if any(r["by_model"] for r in rows[:ROWS_CAP]):
        notes.append(NOTES["model"])
    if stale:
        notes.append(f"{stale} stale {'answer was' if stale == 1 else 'answers were'} left out: written against a different "
                     "version of its question")
    if library.as_of is None:
        notes.append(NOT_GIVEN)
    notes += serve._expiry(library) + shown.notes
    if more:
        notes.append(f"cut: {more} questions are not in the document (the cap is {ROWS_CAP})")
    return document, notes, more


def run(library, token):
    """(the answer, the exit code)."""
    try:
        document, notes, more = build(library, token)
    except serve.Refusal as refusal:
        answer = contract.failure("export", refusal.code, str(refusal), private=library.private)
        return answer, contract.exit_of(answer)
    answered = contract.answer("export", {"context": document, "total": len(document["questions"]) + more, "more": more},
                               notes=library.folder_notes() + notes, cut=bool(more), private=library.private)
    return answered, contract.exit_of(answered, library.incomplete() or bool(more))
