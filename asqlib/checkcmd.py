"""`asq check`: the independent checker (asqlib/lint.py) over a data folder, as a command.

Exit 0 clean, 3 only notes, 1 a problem (a failed check: the problems are in the answer's error), 2 the folder cannot be read.
The checker imports nothing of this package; this file only runs it and puts what it says in an answer.
"""

from . import contract, lint
from .model import NOTE_CAP, ROWS_CAP


def run(root, catalogues, as_of, private):
    """(the answer, the exit code)."""
    try:
        problems, notes = lint.check_folder(root, catalogues, as_of)
    except lint.FolderUnreadable:
        document = contract.failure("check", "bad-input", "the data folder cannot be read", private=private)
        return document, contract.exit_of(document)
    if problems:
        shown = problems[:ROWS_CAP]
        if len(problems) > ROWS_CAP:
            shown.append(f"and {len(problems) - ROWS_CAP} more problems")
        document = contract.failure("check", "rejected", f"the checker reports {len(problems)} "
                                    f"{'problem' if len(problems) == 1 else 'problems'}", problems=shown, private=private)
        return document, contract.exit_of(document)
    more = max(0, len(notes) - NOTE_CAP)
    data = {"problems": 0, "notes": len(notes), "more": more, "text": f"0 problems, {len(notes)} notes"}
    shown = notes[:NOTE_CAP] + ([f"and {more} more notes"] if more else [])
    document = contract.answer("check", data, notes=shown, cut=bool(more), private=private)
    return document, contract.exit_of(document, bool(notes))
