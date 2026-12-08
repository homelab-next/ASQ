"""The independent checker, wired in: every write is checked before it is kept.

`check_before_write(folder_view)` is called with the data folder as it WOULD be after a write, before anything is written:
`folder_view` maps each record's path inside the data folder (`questions/ASQ-0001.json`) to the text of that file, the
records about to be written included. It returns a list of lines, each one HARD problem the checker (`asqlib/lint.py`, which
shares no code with the library) finds; [] means nothing to say. Notes are not problems: a note never refuses a write. A write
that would add a problem the folder did not already have is refused (exit 1, the checker's reasons, nothing written); a
problem the folder already had is not this write's, so a damaged folder can still be written to (`write.guard`).
"""

from . import lint


def check_before_write(folder_view):
    problems, _ = lint.check_files(folder_view)
    return problems
