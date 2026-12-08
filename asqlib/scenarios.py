"""Scenarios (design 12.4): invented end-to-end runs, each with the exit of every step and the states it must end in.

Each folder under data/scenarios/ holds `scenario.toml` and the files its steps name (`@path` is relative to the scenario's
folder). A step is one of

    run = [...]               a command of the library, run in this process with `--json` and `--data` a temporary folder
    edit = {file, old, new}   a hand edit of a stored file (the library never edits a record: only a person can)
    copy = {from, to}         a copy of a stored file (two files with one ID)

A `run` step says the exit it must give, and may say `notes` (each must be part of some note of the answer), `contains` and
`absent` (text the whole answer must, or must not, hold). Every answer is held to the envelope of the contract (Q27, Q29: its
keys, a cut counted, no traceback). At the end `list` (with the scenario's `as_of`, if it names one) must show the states of
`[expect.states]`, and `get` of a decision its standing in `[expect.standing]`. Nothing here reads a clock or the network.
"""

import contextlib
import io
import json
import os
import shutil
import tempfile
import tomllib

from . import contract
from .model import STATES

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "scenarios")
ENVELOPE = ("schema", "library", "version", "command", "ok", "private", "notes", "cut")


def names():
    return sorted(n for n in os.listdir(ROOT) if os.path.isfile(os.path.join(ROOT, n, "scenario.toml")))


def command(argv):
    """(exit code, the parsed answer or None) of one command of the library, run in this process."""
    from . import cli
    out = io.TextIOWrapper(io.BytesIO(), encoding="utf-8")
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        code = cli.main(list(argv))
    out.flush()
    try:
        return code, json.loads(out.buffer.getvalue().decode("utf-8"))
    except ValueError:
        return code, None


def envelope_problems(document):
    """What is wrong with one answer by the contract's envelope: its keys, a cut that is not counted, a traceback."""
    if not isinstance(document, dict) or document.get("schema") != "library-answer/1":
        return ["it is not a library-answer/1"]
    found = [f"it has no {key}" for key in ENVELOPE if key not in document]
    if document.get("ok") is True and not isinstance(document.get("data"), dict):
        found.append("ok is true and it has no data")
    if document.get("ok") is False and not isinstance(document.get("error", {}).get("code"), str):
        found.append("ok is false and it has no error code")
    if document.get("cut") is True and not (isinstance(document.get("data"), dict) and document["data"].get("more", 0) >= 1):
        found.append("it is a cut and data.more does not count it")
    if "Traceback (most recent call last)" in json.dumps(document):
        found.append("it holds a traceback")
    return found


def _argv(step, base, data):
    out = [os.path.join(base, a[1:]) if a.startswith("@") else a for a in step["run"]]
    return [*out, "--json", "--data", data]


def _edit(data, spec):
    path = os.path.join(data, spec["file"])
    with open(path, encoding="utf-8") as handle:
        body = handle.read()
    if spec["old"] not in body:
        return False
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(body.replace(spec["old"], spec["new"], 1))
    return True


def play(name, data):
    """Play the steps of a scenario into the folder `data` (made by the caller): (the spec, the problems the steps found, how
    many answers were checked). A hand edit or a copy is done as the scenario says; nothing is removed."""
    base = os.path.join(ROOT, name)
    with open(os.path.join(base, "scenario.toml"), "rb") as handle:
        spec = tomllib.load(handle)
    problems, answers = [], 0
    for number, step in enumerate(spec["step"], 1):
        if "edit" in step:
            if not _edit(data, step["edit"]):
                problems.append(f"step {number} (edit): the text to change is not in {step['edit']['file']}")
            continue
        if "copy" in step:
            shutil.copyfile(os.path.join(data, step["copy"]["from"]), os.path.join(data, step["copy"]["to"]))
            continue
        label = f"step {number} ({step['run'][0]})"
        code, document = command(_argv(step, base, data))
        if code != step["exit"]:
            problems.append(f"{label} exited {code}, expected {step['exit']}")
        if document is None:
            problems.append(f"{label} printed no answer")
            continue
        answers += 1
        problems += [f"{label}: {p}" for p in envelope_problems(document)]
        said = json.dumps(document)
        for want in step.get("contains", []):
            if want not in said:
                problems.append(f"{label}: the answer does not hold {want!r}")
        for banned in step.get("absent", []):
            if banned in said:
                problems.append(f"{label}: the answer holds {banned!r}")
        for want in step.get("notes", []):
            if not any(want in note for note in document.get("notes", [])):
                problems.append(f"{label}: no note holds {want!r}")
    return spec, problems, answers


def run_one(name):
    """The result of one scenario: {name, title, steps, answers, problems, ok}."""
    work = tempfile.mkdtemp(dir=os.environ.get("TMPDIR") or ("/dev/shm" if os.path.isdir("/dev/shm") else None))
    try:
        data = os.path.join(work, "data")
        os.mkdir(data)
        spec, problems, answers = play(name, data)
        expect = spec.get("expect", {})
        asked = ["--as-of", spec["as_of"]] if "as_of" in spec else []
        listed = command(["list", "--json", "--data", data, *asked])[1] or {}
        have = {row["id"]: row["state"] for row in listed.get("data", {}).get("items", [])}
        for ident, want in sorted(expect.get("states", {}).items()):
            if have.get(ident) != want:
                problems.append(f"{ident} is {have.get(ident)}, expected {want}")
        for ident, want in sorted(expect.get("standing", {}).items()):
            got = (command(["get", ident, "--json", "--data", data])[1] or {}).get("data", {}).get("standing")
            if got != want:
                problems.append(f"{ident} has the standing {got}, expected {want}")
        for state in have.values():
            if state not in STATES:
                problems.append(f"a state that is not one of the design's: {state}")
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return {"name": name, "title": spec.get("title", ""), "steps": len(spec["step"]), "answers": answers,
            "problems": problems, "ok": not problems}


def run_all(only=None):
    return [run_one(n) for n in names() if only is None or n == only]


def answer(results, private=False):
    """(the answer, the exit code) of `asq scenarios`."""
    failed = [r for r in results if not r["ok"]]
    if failed:
        problems = [f"{r['name']}: {p}" for r in failed for p in r["problems"]][:200]
        document = contract.failure("scenarios", "rejected", f"{len(failed)} of {len(results)} scenarios failed",
                                    problems=problems, private=private)
        return document, contract.exit_of(document)
    rows = [{"name": r["name"], "title": r["title"], "steps": r["steps"], "answers_checked": r["answers"]} for r in results]
    data = {"scenarios": rows, "total": len(rows), "failed": 0, "more": 0,
            "text": "\n".join(f"{r['name']}  steps {r['steps']}  answers checked {r['answers']}" for r in results)}
    document = contract.answer("scenarios", data, private=private)
    return document, contract.exit_of(document)
