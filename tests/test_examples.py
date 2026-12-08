"""The shipped example folder is made by running the library: a test makes it again and compares the bytes. It covers every
state, holds no private data, and its hashes recompute."""
import json
import re
import unittest

from asqlib import canon, state, store
from asqlib.model import STATES
from .make_examples import build
from .support import EXAMPLES, REPO, release, run_json, tmp


def files(root):
    return {str(p.relative_to(root)): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


class Made(unittest.TestCase):
    def test_the_shipped_folder_is_what_the_library_makes_byte_for_byte(self):
        work = tmp(self)
        made = build(work / "examples")
        self.assertEqual(files(made), files(EXAMPLES))

    def test_every_state_is_there(self):
        _, found, _ = run_json(["list", "--as-of", "2026-12-01"])
        self.assertEqual({r["state"] for r in found["data"]["items"]}, set(STATES))

    def test_the_folder_reads_clean(self):
        s = store.read(str(EXAMPLES))
        d = state.derive(s)
        self.assertEqual((s.notes, d.notes), ([], []))
        self.assertEqual(len(s.records["question"]), 9)

    def test_the_hashes_recompute(self):
        s = store.read(str(EXAMPLES))
        for q in s.records["question"].values():
            f = q.fields
            raw = json.loads((EXAMPLES / "questions" / f"{q.id}.json").read_text(encoding="utf-8"))
            self.assertEqual(raw["content_hash"], canon.sha256({k: v for k, v in raw.items() if k != "content_hash"}), q.id)
            self.assertEqual(q.sha256, raw["content_hash"])
        for kind, field, target in (("answer", "question_sha256", "question"), ("assignment", "question_sha256", "question"),
                                    ("decision", "answer_sha256", "answer")):
            for r in s.records[kind].values():
                self.assertEqual(r.fields[field], s.records[target][r.fields[target]].sha256, r.id)

    def test_nothing_stored_is_computed(self):
        for path in EXAMPLES.rglob("*.json"):
            text = path.read_text(encoding="utf-8")
            for word in ('"state"', '"trust_status"', '"stale"'):
                self.assertNotIn(word, text, path.name)

    def test_the_examples_hold_no_private_data(self):
        pattern = re.compile(r"/home/|/Users/|/dev/shm|\b(10|127)\.\d+\.\d+\.\d+\b|\b192\.168\.|\b172\.(1[6-9]|2\d|3[01])\.|"
                             r"@[a-z0-9-]+\.[a-z]{2,}", re.I)
        for path in (REPO / "asqlib" / "data").rglob("*"):
            if path.is_file():
                self.assertIsNone(pattern.search(path.read_text(encoding="utf-8")), path.name)

    def test_one_checked_one_unchecked_one_stale_against_the_shipped_snapshot(self):
        hunt = str(REPO / "asqlib" / "data" / "catalogues" / "hunt-example.json")
        code, found, _ = run_json(["get", "ASQ-0001", "--catalogue", hunt])
        self.assertEqual((code, found["data"]["staleness"]), (0, "fresh"))
        code, found, _ = run_json(["get", "ASQ-0007", "--catalogue", hunt])
        self.assertEqual((code, found["data"]["staleness"]), (3, "stale"))
        self.assertIn("stale: the target content has changed since this question was written", found["notes"])
        code, found, _ = run_json(["get", "ASQ-0003"])
        self.assertEqual([r["checked"] for r in found["data"]["record"]["block_checks"]], [False])
        self.assertIn("blocks: not checked (no catalogue for plans)", found["data"]["record"]["defaults"])


if __name__ == "__main__":
    unittest.main()
