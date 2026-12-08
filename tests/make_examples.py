"""Make the shipped example folder (asqlib/data/examples) BY RUNNING THE LIBRARY: nothing in it is hand-written.

    python3 -m tests.make_examples DEST      make the folder at DEST (a new or empty folder)
    python3 -m tests.make_examples --ship    replace the shipped folder with a fresh one

The inputs are the invented hand-off files and catalogue snapshots under asqlib/data. The sequence is the one a person would
type: three collect calls, two ask calls (one replaces a question), the assignments, the answers (one drafted by a model), and
the decisions (a reject, then a later accept of another answer to the same question). A test makes the folder again and
compares it with the shipped one byte for byte. It covers every state: ASQ-0001 answered (and expired with an --as-of after
2026-02-01), ASQ-0002 and ASQ-0008 accepted-stated, ASQ-0003 superseded, ASQ-0004 assigned, ASQ-0005 rejected-stated,
ASQ-0006 and ASQ-0009 open, ASQ-0007 answered by a model and stale against the shipped hunt snapshot.
"""

import copy
import json
import shutil
import sys
from pathlib import Path

from asqlib import canon
from .support import REPO, release, run, tmp

DATA = REPO / "asqlib" / "data"
SHIPPED = DATA / "examples"
ASK = DATA / "ask"
CATALOGUES = DATA / "catalogues"
SHA_A = "5f0c1d2e3a4b5c6d7e8f90a1b2c3d4e5f60718293a4b5c6d7e8f9a0b1c2d3e4f"
SHA_B = "9a8b7c6d5e4f30211203f4e5d6c7b8a99a8b7c6d5e4f30211203f4e5d6c7b8a9"


def earlier_hunt(path):
    """The hunt snapshot as it was before an item changed: the one ASQ-0007 is checked against, so a read with the shipped
    snapshot finds it stale."""
    found = copy.deepcopy(json.loads(CATALOGUES.joinpath("hunt-example.json").read_text(encoding="utf-8")))
    for item in found["items"]:
        if item["id"] == "T1543.003":
            item["sha256"] = "ab" * 32
    found["version"] = "0.0.9"
    found["content_sha256"] = canon.sha256({k: v for k, v in found.items() if k not in ("content_sha256", "taken")})
    Path(path).write_text(json.dumps(found, indent=1, sort_keys=True), encoding="utf-8")
    return path


def steps(work):
    hunt, harden = CATALOGUES / "hunt-example.json", CATALOGUES / "harden-example.json"
    old = earlier_hunt(work / "hunt-before.json")
    return [
        ["collect", ASK / "hunt-questions.toml", "--catalogue", hunt, "--catalogue", harden, "--date", "2026-01-02"],
        ["collect", ASK / "clear-questions.json", "--date", "2026-01-05"],
        ["collect", ASK / "old-hunt.toml", "--catalogue", old, "--date", "2026-01-06"],
        ["ask", "--kind", "RFI", "--text", "Does the on-call rota cover weekends?", "--why", "Blocks the escalation plan.",
         "--asked-by", "A. Lead", "--answerable-by", "duty-manager", "--priority", "normal", "--due", "2099-01-01",
         "--date", "2026-02-02"],
        ["ask", "--kind", "FFIR", "--text", "Which sites are out of scope of the scheduled task hunt, and why?",
         "--why", "Blocks the plan for scheduled tasks.", "--asked-by", "hunt", "--replaces", "ASQ-0003",
         "--date", "2026-02-03"],
        ["assign", "ASQ-0001", "--to", "intel-desk", "--by", "A. Lead", "--date", "2026-01-08", "--due", "2026-02-01"],
        ["assign", "ASQ-0004", "--to", "identity-owner", "--by", "A. Lead", "--date", "2026-01-09"],
        ["answer", "ASQ-0001", "--text", "Two sites run it: site A and site B.", "--by", "A. Analyst", "--date", "2026-01-20",
         "--evidence", "ledger line 14", "--evidence", SHA_A, "--confidence", "medium"],
        ["answer", "ASQ-0002", "--text", "Yes: remote login is limited to the management network.", "--by", "N. Owner",
         "--date", "2026-01-25", "--evidence", SHA_B, "--confidence", "high"],
        ["answer", "ASQ-0005", "--text", "Nobody: the rule holds for everyone.", "--by", "P. Owner", "--date", "2026-01-26"],
        ["answer", "ASQ-0007", "--text", "Probably yes: the hunt reads the service install events.", "--by", "draft-model",
         "--date", "2026-02-10", "--by-model"],
        ["answer", "ASQ-0008", "--text", "Yes, on weekdays only.", "--by", "D. Manager", "--date", "2026-02-05"],
        ["answer", "ASQ-0008", "--text", "Yes: a weekend rota was added in the spring.", "--by", "D. Manager",
         "--date", "2026-04-01", "--evidence", "rota page 2", "--confidence", "high"],
        ["accept", "ASQ-0002", "--by", "B. Reviewer", "--date", "2026-02-01"],
        ["reject", "ASQ-0005", "--by", "B. Reviewer", "--date", "2026-02-02", "--reason", "The answer does not say which rule."],
        ["reject", "ASQ-0008", "--answer", "ANS-0005", "--by", "B. Reviewer", "--date", "2026-04-02",
         "--reason", "Out of date."],
        ["accept", "ASQ-0008", "--answer", "ANS-0006", "--by", "B. Reviewer", "--date", "2026-04-03"],
    ]


def build(dest):
    """Make the folder at dest; every command must exit 0 or 3 (a snapshot note), else RuntimeError names it."""
    dest = Path(dest)
    dest.mkdir(exist_ok=True)
    work = tmp()
    try:
        for argv in steps(work):
            code, out, err = run([*argv, "--data", dest])
            if code not in (0, 3):
                raise RuntimeError(f"{argv[0]} exited {code}: {out[:300]} {err[:300]}")
    finally:
        release(work)
    return dest


def main(argv):
    if argv == ["--ship"]:
        work = tmp()
        try:
            made = build(work / "examples")
            for kind in ("questions", "assignments", "answers", "decisions"):
                shutil.rmtree(SHIPPED / kind, ignore_errors=True)
                shutil.copytree(made / kind, SHIPPED / kind)
        finally:
            release(work)
        return 0
    if len(argv) == 1 and not argv[0].startswith("-"):
        build(argv[0])
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
