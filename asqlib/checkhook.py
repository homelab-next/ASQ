"""The one place an independent checker is wired in later.

`check_before_write(folder_view)` is called with the data folder as it WOULD be after a write, before anything is written:
`folder_view` maps each record's path inside the data folder (`questions/ASQ-0001.json`) to the text of that file, the
records about to be written included. It returns a list of lines, each one problem it found; [] means nothing to say.
A write that would add a problem the folder did not already have is refused (exit 1, nothing written). For now it finds
nothing: a later step puts the checker here, and no other module changes.
"""


def check_before_write(folder_view):
    return []
