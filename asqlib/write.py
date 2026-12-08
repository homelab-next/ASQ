"""Writing a record: once, whole, and nowhere else than under the data folder (design 1.9, Q36).

A record is written to a temporary file in the same folder and then put in place under its name with a hard link, which fails
when the name is taken, so a record is never overwritten and a reader never sees half of one. A failure leaves the temporary
file removed. Before anything is written, the folder as it would be goes through `checkhook.check_before_write`. Nothing here
reads a clock or the environment.
"""

import os
import tempfile

from . import checkhook
from .model import FILE_BYTES, FILES_CAP, KINDS


class FolderError(Exception):
    """The folder a record goes in cannot be used."""


class Refused(Exception):
    """The checker reports a problem the records about to be written would bring; the problems are in `problems`."""

    def __init__(self, problems):
        super().__init__("the checker refuses the record")
        self.problems = problems


def folder_view(root, extra=None):
    """{path inside the data folder: the text of the file} for the records in the four folders, with `extra` (the same form)
    put in. A file larger than the limit, a link or a name that is not a file is read as empty text: the checker sees it is
    there and cannot read it."""
    view = {}
    for folder, _, _ in KINDS.values():
        path = os.path.join(root, folder)
        if os.path.islink(path) or not os.path.isdir(path):
            continue
        try:
            names = sorted(os.listdir(path))[:FILES_CAP]
        except OSError:
            continue
        for name in names:
            full = os.path.join(path, name)
            try:
                if os.path.islink(full) or not os.path.isfile(full) or os.path.getsize(full) > FILE_BYTES:
                    view[f"{folder}/{name}"] = ""
                    continue
                with open(full, "rb") as handle:
                    view[f"{folder}/{name}"] = handle.read().decode("utf-8", "replace")
            except OSError:
                view[f"{folder}/{name}"] = ""
    view.update(extra or {})
    return view


def guard(root, planned):
    """Check the data folder as it would be with `planned` (a list of (folder name, file name, text)) in it, before anything is
    written. A problem the folder did not already have is refused with Refused (nothing is written); a problem the folder
    already had is not this write's, so a damaged folder can still be added to."""
    extra = {f"{sub}/{name}": body for sub, name, body in planned}
    before = folder_view(root)
    after = folder_view(root, extra)
    found = checkhook.check_before_write(after)
    new = [p for p in found if p not in checkhook.check_before_write(before)] if found else []
    if new:
        raise Refused(new)


def folder(root, name):
    """The path of root/name made ready for a record: made if it is not there; a link or a file in its place is refused."""
    path = os.path.join(root, name)
    if os.path.islink(path) or (os.path.lexists(path) and not os.path.isdir(path)):
        raise FolderError(f"{name} is not a folder of the data folder")
    try:
        os.makedirs(path, exist_ok=True)
    except OSError:
        raise FolderError(f"{name} cannot be made in the data folder") from None
    return path


def once(path, name, text):
    """Write text as path/name. FileExistsError when the name is taken (nothing is changed); OSError when it cannot be
    written (nothing is left behind)."""
    fd, partial = tempfile.mkstemp(dir=path, prefix=".part-", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(text.encode("utf-8"))
            handle.flush()
            os.fsync(handle.fileno())
        final = os.path.join(path, name)
        try:
            os.link(partial, final)
        except FileExistsError:
            raise
        except OSError:
            # no hard links here: put it in place by a rename, after looking that the name is free
            if os.path.lexists(final):
                raise FileExistsError(name) from None
            os.rename(partial, final)
    finally:
        try:
            os.unlink(partial)
        except FileNotFoundError:
            pass
