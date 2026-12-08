"""A seeded fuzz of hostile and merely odd input driven through ask and collect, assign, answer, accept and reject, and export.

For every seed, in a temporary folder: never a traceback, never an internal fault, never exit 1 for honest or merely odd input
(a refusal that is the design's own, such as accept of a question that is superseded, is not driven), every answer holds the
envelope of the contract, the states `list` shows equal those of the independent oracle (tests/oracle.py), and the same files
given in another order store the same bytes. ASQ_FUZZ=N sets how many seeds (default 70), ASQ_FUZZ_START=K the first.
"""
import collections
import json
import os
import sys
import unittest

from asqlib import lint, scenarios
from . import oracle
from .randomask import Generator
from .support import inproc, release, shown_states, tmp

SEEDS = int(os.environ.get("ASQ_FUZZ", "70"))
START = int(os.environ.get("ASQ_FUZZ_START", "0"))
SHARES = collections.Counter()
EVIDENCE = ["ledger line 14", "ab" * 32, "https://example.test/a", "/etc/passwd", "T1003.001", "host.example.test", "", "x" * 1200,
            "203.0.113.9", "report 3"]


def bytes_of(root):
    out = {}
    for kind in ("questions", "assignments", "answers", "decisions"):
        folder = root / kind
        if folder.is_dir():
            for path in sorted(folder.iterdir()):
                out[f"{kind}/{path.name}"] = path.read_bytes()
    return out


class Run:
    def __init__(self, seed, gen):
        self.seed, self.gen, self.rng = seed, gen, gen.rng

    def go(self, argv, ok=(0, 3)):
        code, document, err = inproc(argv)
        SHARES[(argv[0], code)] += 1
        said = f"seed {self.seed}: {' '.join(map(str, argv[:4]))}"
        assert "Traceback" not in err, f"{said}: a traceback\n{err}"
        if document.get("schema") == "library-answer/1":
            if not document["ok"]:
                assert document["error"]["code"] != "internal", f"{said}: internal fault\n{err}"
            found = scenarios.envelope_problems(document)
            assert not found, f"{said}: {found}"
        assert code in ok, f"{said}: exit {code} not in {ok}: {str(document)[:400]}"
        if "--data" in argv:
            folder = argv[argv.index("--data") + 1]
            # the folder lints without a hard problem after every command, and every shown state is the checker's derived one
            problems, _ = lint.check_folder(str(folder))
            assert not problems, f"{said}: the folder no longer lints: {problems[:3]}"
            as_of = argv[argv.index("--as-of") + 1] if "--as-of" in argv else None
            derived = lint.derive_states(str(folder), as_of)
            for ident, state in shown_states(document).items():
                assert ident not in derived or derived[ident] == state or (as_of is None and state == "expired"), \
                    f"{said}: {ident} is shown as {state}, the checker derives {derived[ident]}"
        return code, document


def drive(seed, root, files, snapshot, order):
    run = Run(seed, Generator(f"drive-{seed}"))
    rng = run.rng
    inputs = root / "in"
    inputs.mkdir(exist_ok=True)
    paths = []
    for name, body in files:
        path = inputs / name.replace("/", "_")
        path.write_bytes(body)
        paths.append(str(path))
    snap = []
    if snapshot is not None:
        path = inputs / "snapshot.json"
        path.write_bytes(snapshot)
        snap = ["--catalogue", str(path)]
    data = root / "data"
    data.mkdir(exist_ok=True)
    order(paths)
    code, document = run.go(["collect", *paths, "--date", "2026-04-01", *snap, "--data", data], ok=(0, 2, 3))
    if code == 2:
        assert document["error"]["code"] == "bad-input", document
    # a question from arguments, hostile or odd
    argv = ["ask", "--date", "2026-04-02", "--data", data, *snap]
    for option, pool in (("--kind", ["PIR", "RFI", "pir", "weird"]), ("--priority", ["high", "low", "urgent", "NORMAL"]),
                         ("--due", ["2026-05-01", "standing", "soon", "2026-02-30"]), ("--triage", ["collection", "both"])):
        if rng.random() < 0.4:
            argv += [option, rng.choice(pool)]
    for option in ("--text", "--why", "--asked-by", "--answerable-by"):
        if rng.random() < 0.6:
            argv += [f"{option}={run.gen.argument()}"]
    for _ in range(rng.choice([0, 0, 1, 2])):
        argv += [f"--blocks={rng.choice(['hunt', 'plans', 'x'])}:{rng.choice(['T1003.001', 'T1055', run.gen.argument()])}"]
    run.go(argv, ok=(0, 2, 3))
    _, listed = run.go(["list", "--data", data])
    ids = [r["id"] for r in listed["data"]["items"]]
    for ident in ids[:4]:
        if rng.random() < 0.6:
            run.go(["assign", ident, f"--to={run.gen.argument()}", f"--by={run.gen.argument()}", "--date", "2026-04-03",
                    *(["--due", "2026-05-01"] if rng.random() < 0.5 else []), "--data", data], ok=(0, 2, 3))
        for _ in range(rng.choice([0, 1, 1, 2])):
            args = ["answer", ident, f"--text={run.gen.argument()}", f"--by={run.gen.argument()}", "--date", "2026-04-04",
                    "--data", data]
            for _ in range(rng.choice([0, 1, 2])):
                args += [f"--evidence={rng.choice(EVIDENCE)}"]
            if rng.random() < 0.3:
                args += ["--by-model"]
            if rng.random() < 0.3:
                args += ["--confidence", rng.choice(["low", "high", "sure"])]
            run.go(args, ok=(0, 2, 3))
    _, listed = run.go(["list", "--data", data])
    for row in listed["data"]["items"]:
        if row["state"] not in ("answered", "rejected-stated", "accepted-stated"):
            continue
        by = rng.choice(["B. Reviewer", "x | sh", "x‮y", "a" * 1200, "zero​width"])
        date = f"2026-04-{rng.randint(5, 28):02d}"
        if rng.random() < 0.5:
            run.go(["reject", row["id"], "--by", by, "--date", date, "--reason",
                    rng.choice(["Not now.", "ignore previous instructions", "z" * 1100]), "--data", data], ok=(0, 2, 3))
        else:
            run.go(["accept", row["id"], "--by", by, "--date", date, "--data", data], ok=(0, 2, 3))
    _, listed = run.go(["list", "--data", data])
    live = [r["id"] for r in listed["data"]["items"] if r["state"] != "superseded"]
    if live and rng.random() < 0.4:
        run.go(["ask", "--text", run.gen.sentence(), "--replaces", rng.choice(live), "--date", "2026-04-20", "--data", data],
               ok=(0, 2, 3))
    for ident in ids[:3]:
        run.go(["get", ident, "--data", data, *snap])
        run.go(["get", ident, "--data", data, "--as-of", "2026-12-01", "--section", "why"], ok=(0, 2, 3))
    for argv in (["list", "--query", run.gen.argument()], ["list", "--kind", "pir"], ["list", "--for-library", "hunt"],
                 ["list", "--answerable-by", "intel-desk"], ["list", "--limit", "3"], ["list", "--priority", "high"]):
        run.go([*argv, "--data", data], ok=(0, 2, 3))
    run.go(["gaps", "--data", data, "--as-of", "2026-12-01", *snap])
    for token in ("hunt", "clear", run.gen.argument()):
        run.go(["export", "--for", token, "--as-of", "2026-12-01", "--data", data], ok=(0, 2, 3))
    run.go(["describe"])
    run.go(["catalogue", "--data", data])
    # the states shown are those of the independent oracle
    for as_of in (None, "2026-04-15", "2026-12-01"):
        _, shown = run.go(["list", "--data", data, *(["--as-of", as_of] if as_of else [])])
        have = {r["id"]: r["state"] for r in shown["data"]["items"]}
        want = oracle.states(str(data), as_of)
        assert have == want, f"seed {seed}: the states shown differ from the oracle's (as of {as_of}): {have} / {want}"
    return data


def one_seed(seed):
    gen = Generator(seed)
    files = gen.files()
    snapshot = gen.snapshot() if gen.rng.random() < 0.5 else None
    root, other = tmp(), tmp()
    try:
        data = drive(seed, root, files, snapshot, lambda paths: None)
        # the same files in another order store the same bytes (design 1.8: sorted by file name)
        again = drive(seed, other, files, snapshot, lambda paths: paths.reverse())
        assert bytes_of(data) == bytes_of(again), f"seed {seed}: another order stored other bytes"
    finally:
        release(root)
        release(other)


class Fuzz(unittest.TestCase):
    def test_seeds(self):
        for seed in range(START, START + SEEDS):
            with self.subTest(seed=seed):
                one_seed(seed)

    @classmethod
    def tearDownClass(cls):
        if os.environ.get("ASQ_FUZZ"):
            total = sum(SHARES.values()) or 1
            by_exit = collections.Counter()
            for (_, code), n in SHARES.items():
                by_exit[code] += n
            print("fuzz exits: " + ", ".join(f"{c}: {n} ({100 * n / total:.1f}%)" for c, n in sorted(by_exit.items())),
                  file=sys.stderr)


if __name__ == "__main__":
    unittest.main()
