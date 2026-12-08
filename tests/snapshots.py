"""Catalogue snapshots (library-catalogue/1) made for the tests, with the hash the contract gives them."""
import json

from asqlib import canon

H = "ab" * 32


def doc(library="hunt", items=(("T1003.001", "11" * 32),), version="0.1.0", **kw):
    found = {"schema": "library-catalogue/1", "library": library, "version": version,
             "items": [{"id": i, "kind": "technique", "title": f"title of {i}", "sections": [], "status": "drafted",
                        "sha256": h} for i, h in items], "vocab": {}}
    found.update(kw)
    if "content_sha256" not in kw:
        found["content_sha256"] = canon.sha256({k: v for k, v in found.items() if k not in ("content_sha256", "taken")})
    return found


def put(root, name, value):
    """Write a snapshot (a dict, or raw text/bytes) as root/name."""
    from .support import write
    return write(root, name, value)


def seal(found):
    """The same document with its content_sha256 made right again after an edit."""
    found = dict(found)
    found["content_sha256"] = canon.sha256({k: v for k, v in found.items() if k not in ("content_sha256", "taken")})
    return found
