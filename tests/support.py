"""Helpers of the tests: temporary folders that are removed by their exact path, and a fresh process of the command."""

import atexit
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
EXAMPLES = REPO / "asqlib" / "data" / "examples"
_made = []


def place():
    """Where the test folders go: the folder TMPDIR names, else /dev/shm, else the default place."""
    return os.environ.get("TMPDIR") or ("/dev/shm" if os.path.isdir("/dev/shm") else None)


def tmp(test=None):
    """A new folder; removed by its exact path when `test` ends (else at the end of the process)."""
    path = Path(tempfile.mkdtemp(dir=place()))
    _made.append(path)
    if test is not None:
        test.addCleanup(release, path)
    return path


def release(path):
    shutil.rmtree(path, ignore_errors=True)
    if path in _made:
        _made.remove(path)


atexit.register(lambda: [release(path) for path in list(_made)])


def write(folder, name, value):
    """A JSON file `name` (a path under folder) holding value, or the bytes/text given."""
    path = Path(folder) / name
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(value, bytes):
        path.write_bytes(value)
    elif isinstance(value, str):
        path.write_text(value, encoding="utf-8")
    else:
        path.write_text(json.dumps(value, indent=1, sort_keys=True), encoding="utf-8")
    return path


def after(argv, name):
    """The values of an option the command line holds."""
    return [str(argv[i + 1]) for i, a in enumerate(argv[:-1]) if a == name]


def shown_states(node):
    """{question ID: the state an answer shows for it} over every table of the answer that holds both."""
    found = {}
    if isinstance(node, dict):
        if isinstance(node.get("id"), str) and node["id"].startswith("ASQ-") and isinstance(node.get("state"), str):
            found[node["id"]] = node["state"]
        for value in node.values():
            found.update(shown_states(value))
    elif isinstance(node, list):
        for value in node:
            found.update(shown_states(value))
    return found


def checked(argv, document):
    """Pass an answer through the independent checker over the data folder it was made from: a disagreement is a failure of
    the test (an answer, an export document, and every state it shows equal to the checker's derived one)."""
    from asqlib import lint
    folder = (after(argv, "--data") or [str(EXAMPLES)])[-1]
    as_of = (after(argv, "--as-of") or [None])[-1]
    catalogues = after(argv, "--catalogue")
    for private in after(argv, "--context"):        # the overlay's snapshots are snapshots on this read too
        found = Path(private) / "asq" / "catalogues"
        catalogues += [str(p) for p in sorted(found.glob("*.json"))] if found.is_dir() and not found.is_symlink() else []
    problems = []
    try:
        if isinstance(document, dict) and document.get("schema") == "library-answer/1":
            problems += lint.check_answer(document, folder, as_of, catalogues)
            if document.get("ok") and document.get("command") == "export" and "context" in document.get("data", {}):
                problems += lint.check_context(document["data"]["context"], folder, as_of)
        elif isinstance(document, dict) and document.get("schema") == "asq-context/1":
            problems += lint.check_context(document, folder, as_of)
        derived = lint.derive_states(folder, as_of)
        for ident, state in shown_states(document).items():
            if ident in derived and derived[ident] != state and not (as_of is None and state == "expired"):
                problems.append(f"{ident} is shown as {state}, the checker derives {derived[ident]}")
    except (lint.FolderUnreadable, ValueError):      # a folder or a date the command itself refused
        pass
    if problems:
        raise AssertionError("the checker disagrees with the answer of " + " ".join(map(str, argv[:2])) + ": "
                             + "; ".join(problems[:5]))


def inproc(argv, unchecked=False):
    """(exit code, the parsed answer, standard error) of a command run in this process (much faster than a fresh one). The
    command is given --json; a refusal to print one is an AssertionError. The answer goes through the independent checker."""
    import io
    from unittest import mock
    from asqlib import cli
    out, err = io.TextIOWrapper(io.BytesIO(), encoding="utf-8"), io.StringIO()
    with mock.patch("sys.stdout", out), mock.patch("sys.stderr", err):
        code = cli.main([*map(str, argv), "--json"])
    out.flush()
    raw = out.buffer.getvalue().decode("utf-8")
    document = json.loads(raw)
    if not unchecked:
        checked(argv, document)
    return code, document, err.getvalue()


def examples_copy(test):
    """A copy of the shipped examples in a temporary folder that is removed when the test ends."""
    root = tmp(test)
    for kind in ("questions", "assignments", "answers", "decisions"):
        shutil.copytree(EXAMPLES / kind, root / kind)
    return root


def run(argv, env=None, cwd=None):
    """(exit code, stdout, stderr) of a fresh process of the command."""
    base = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": str(REPO)}
    done = subprocess.run([sys.executable, "-B", "-m", "asqlib", *map(str, argv)], capture_output=True,
                          env={**base, **(env or {})}, cwd=cwd or REPO, timeout=300)
    return done.returncode, done.stdout.decode("utf-8"), done.stderr.decode("utf-8")


def run_json(argv, unchecked=False, **kw):
    """(exit code, the parsed answer, standard error) of a fresh process of the command, with --json. The answer goes
    through the independent checker (a test that makes a damaged folder on purpose says `unchecked=True`)."""
    code, out, err = run([*argv, "--json"], **kw)
    document = json.loads(out)
    if not unchecked:
        checked(argv, document)
    return code, document, err
