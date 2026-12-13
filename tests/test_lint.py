"""The checker (asqlib/lint.py) against a hand-built clean folder and one-break mutations of it, one per invariant."""
import contextlib
import copy
import io
import json
import os
import subprocess
import sys
import unittest

from asqlib import lint
from . import lintdata as L

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Base(unittest.TestCase):
    def setUp(self):
        self.work = L.tmp(self)
        self.count = 0
        self.snap_path = self.snap()

    def folder(self, recs):
        self.count += 1
        path = os.path.join(self.work, f"f{self.count}")
        L.write(path, recs)
        return path

    def snap(self, doc=None):
        self.count += 1
        path = os.path.join(self.work, f"s{self.count}.json")
        L.write_snapshot(path, doc)
        return path

    def lint(self, recs, cats=None):
        return lint.check_folder(self.folder(recs), [self.snap_path] if cats is None else cats)

    def expect(self, recs, code, kind="problems", cats=None):
        problems, notes = self.lint(recs, cats)
        got = problems if kind == "problems" else notes
        self.assertTrue(any(x.startswith(code + " ") for x in got), f"{code} not in {kind}: {problems} {notes}")
        if kind == "notes":
            self.assertEqual([p for p in problems], [], problems)


def edit(sub, rid, fn):
    return lambda recs: L.mutated(recs, sub, rid, fn)


def setkey(key, value, rehash=False):
    def f(r):
        r[key] = value
        if rehash:
            L.rehash(r)
    return f


def rowkey(n, key, value):
    def f(r):
        r["block_checks"][n][key] = value
        L.rehash(r)
    return f


def delkey(key, rehash=False):
    def f(r):
        r.pop(key)
        if rehash:
            L.rehash(r)
    return f


def add_record(sub, rid, rec):
    def f(recs):
        out = copy.deepcopy(recs)
        out[sub][rid] = rec
        return out
    return f


def new_question(n, **kw):
    kind = kw.pop("kind", "PIR")
    text = kw.pop("text", f"A fresh question number {n}")
    return L.question(n, kind, text, kw.pop("asked", "a person"), **kw)


class Clean(Base):
    def test_the_clean_folder_is_clean(self):
        self.assertEqual(self.lint(L.records()), ([], []))

    def test_without_a_snapshot_only_a_note_says_staleness_is_not_known(self):
        problems, notes = self.lint(L.records(), cats=[])
        self.assertEqual(problems, [])
        self.assertEqual([n.split(" ")[0] for n in notes], ["Q42"])

    def test_states_of_the_clean_folder(self):
        path = self.folder(L.records())
        self.assertEqual(lint.derive_states(path, L.AS_OF), L.EXPECTED_STATES)

    def test_every_state_of_the_design_is_covered(self):
        self.assertEqual(set(L.EXPECTED_STATES.values()), set(lint.STATES))

    def test_the_folder_that_does_not_exist_is_unreadable(self):
        with self.assertRaises(lint.FolderUnreadable):
            lint.check_folder(os.path.join(self.work, "nope"))
        with self.assertRaises(lint.FolderUnreadable):
            lint.derive_states(os.path.join(self.work, "nope"))

    def test_an_empty_folder_is_a_note(self):
        os.makedirs(os.path.join(self.work, "empty"))
        self.assertEqual(lint.check_folder(os.path.join(self.work, "empty"))[0], [])
        self.assertTrue(lint.check_folder(os.path.join(self.work, "empty"))[1])


# (name, mutation of the records, code, "problems" | "notes")
Q = "questions"
CASES = [
    # Q01 to Q04: IDs
    ("Q01 id shape", edit(Q, "ASQ-0005", setkey("id", "ASQ-5")), "Q01", "problems"),
    ("Q01 id not the file name", edit(Q, "ASQ-0005", setkey("id", "ASQ-0055", True)), "Q01", "problems"),
    ("Q01 kind unknown is kept with a note", edit(Q, "ASQ-0005", setkey("kind", "XYZ", True)), "Q01", "notes"),
    ("Q01 kind case", edit(Q, "ASQ-0005", setkey("kind", "pir", True)), "Q01", "notes"),
    ("Q01 priority unknown", edit(Q, "ASQ-0005", setkey("priority", "urgent", True)), "Q01", "notes"),
    ("Q01 triage unknown", edit(Q, "ASQ-0005", setkey("triage", "other", True)), "Q01", "notes"),
    ("Q02 id shape", edit("assignments", "ASG-0001", setkey("id", "ASG-1")), "Q02", "problems"),
    ("Q03 id shape", edit("answers", "ANS-0001", setkey("id", "ANS-")), "Q03", "problems"),
    ("Q04 id shape", edit("decisions", "DEC-0001", setkey("id", "dec-0001")), "Q04", "problems"),
    ("Q01 duplicate id", add_record(Q, "ASQ-0011", L.question(5, "RFI", "Another text", "x")), "Q01", "problems"),
    ("Q02 duplicate id", add_record("assignments", "ASG-0003", L.assignment(1, L.records()["questions"]["ASQ-0004"])), "Q02", "problems"),
    ("Q03 duplicate id", add_record("answers", "ANS-0006", L.answer(1, L.records()["questions"]["ASQ-0001"], "x")), "Q03", "problems"),
    ("Q04 duplicate id", add_record("decisions", "DEC-0006", L.decision(1, L.records()["answers"]["ANS-0001"], "accept")), "Q04", "problems"),
    # Q05
    ("Q05 content hash", edit(Q, "ASQ-0005", setkey("text", "Another text altogether")), "Q05", "problems"),
    ("Q05 hash not hex", edit(Q, "ASQ-0005", setkey("content_hash", "abc")), "SCHEMA", "problems"),
    # Q06
    ("Q06 duplicate", add_record(Q, "ASQ-0011", new_question(11, kind="PIR", text="what does the  alert owner LIST say?", asked="x")), "Q06", "problems"),
    # Q07
    ("Q07 state", edit(Q, "ASQ-0005", setkey("state", "open")), "Q07", "problems"),
    ("Q07 trust_status", edit("answers", "ANS-0001", setkey("trust_status", "drafted")), "Q07", "problems"),
    ("Q07 stale", edit("decisions", "DEC-0001", setkey("stale", False)), "Q07", "problems"),
    ("Q07 nested state", edit(Q, "ASQ-0001", lambda r: r["block_checks"][0]["catalogue"].__setitem__("state", "x")), "Q07", "problems"),
    # Q09, Q43: hashes are stale notes
    ("Q09 stale decision", edit("answers", "ANS-0001", setkey("text", "A changed answer.")), "Q09", "notes"),
    ("Q09 decision hash", edit("decisions", "DEC-0001", setkey("answer_sha256", "0" * 64)), "Q09", "notes"),
    ("Q43 answer stale", edit(Q, "ASQ-0001", setkey("why", "Something else.", True)), "Q43", "notes"),
    ("Q43 assignment stale", edit("assignments", "ASG-0001", setkey("question_sha256", "1" * 64)), "Q43", "notes"),
    # Q11, Q12
    ("Q11 reject no reason", edit("decisions", "DEC-0003", setkey("reason", None)), "Q11", "problems"),
    ("Q11 reject blank reason", edit("decisions", "DEC-0003", setkey("reason", "  ")), "Q11", "problems"),
    ("Q11 no by", edit("decisions", "DEC-0001", delkey("by")), "SCHEMA", "problems"),
    ("Q11 blank by", edit("decisions", "DEC-0001", setkey("by", " ")), "SCHEMA", "problems"),
    ("Q11 bad date", edit("decisions", "DEC-0001", setkey("date", "2026-02-30")), "SCHEMA", "problems"),
    ("Q12 reviewed", edit("answers", "ANS-0001", setkey("reviewed", True)), "Q12", "problems"),
    ("Q12 tested", edit(Q, "ASQ-0005", setkey("tested", True)), "Q12", "problems"),
    # Q16, Q17, Q34
    ("Q16 long text", edit(Q, "ASQ-0005", setkey("text", "x" * 1001, True)), "Q16", "problems"),
    ("Q16 long gap note", edit("answers", "ANS-0003", lambda r: r["gap_notes"].append("g" * 1001)), "Q16", "problems"),
    ("Q16 long evidence", edit("answers", "ANS-0003", lambda r: r["evidence"].append("e" * 1001)), "Q16", "problems"),
    ("Q16 too many evidence", edit("answers", "ANS-0003", setkey("evidence", [f"hunt:T{i}" for i in range(21)])), "Q16", "problems"),
    ("Q17 two spaces", edit(Q, "ASQ-0005", setkey("text", "two  spaces here", True)), "Q17", "notes"),
    ("Q17 not NFKC", edit(Q, "ASQ-0005", setkey("text", "\ufb01le", True)), "Q17", "notes"),
    ("Q34 tab", edit(Q, "ASQ-0005", setkey("text", "a\tb", True)), "Q34", "problems"),
    ("Q34 newline", edit("answers", "ANS-0002", setkey("text", "a\nb")), "Q34", "problems"),
    ("Q34 format char", edit(Q, "ASQ-0005", setkey("text", "a\u200bb", True)), "Q34", "problems"),
    ("Q34 control in a list entry", edit("answers", "ANS-0003", lambda r: r["gap_notes"].append("a\x07b")), "Q34", "problems"),
    # Q18
    ("Q18 imitation", edit(Q, "ASQ-0005", setkey("text", "[withheld: instruction] sneaky", True)), "Q18", "notes"),
    # Q21
    ("Q21 created", edit(Q, "ASQ-0005", setkey("created", "2026-13-01", True)), "SCHEMA", "problems"),
    ("Q21 due word", edit(Q, "ASQ-0005", setkey("due", "tomorrow", True)), "SCHEMA", "problems"),
    ("Q21 due standing case", edit(Q, "ASQ-0004", setkey("due", "Standing", True)), "SCHEMA", "problems"),
    ("Q21 assignment due standing", edit("assignments", "ASG-0001", setkey("due", "standing")), "SCHEMA", "problems"),
    ("Q21 answer date shape", edit("answers", "ANS-0001", setkey("date", "2026-2-1")), "SCHEMA", "problems"),
    ("Q21 answer date time", edit("answers", "ANS-0001", setkey("date", "2026-02-01T10:00:00Z")), "SCHEMA", "problems"),
    # Q29: caps
    ("Q29 blocks", edit(Q, "ASQ-0005", setkey("blocks", [f"hunt:T{i}" for i in range(21)], True)), "Q29", "problems"),
    ("Q29 gap notes", edit("answers", "ANS-0003", setkey("gap_notes", [f"note {i}" for i in range(21)])), "Q29", "problems"),
    # Q31 defaults
    ("Q31 priority row", edit(Q, "ASQ-0004", setkey("defaults", ["priority: high (default)"], True)), "Q31", "problems"),
    ("Q31 blocks row missing", edit(Q, "ASQ-0002", setkey("defaults", [], True)), "Q31", "problems"),
    ("Q31 blocks row spare", edit(Q, "ASQ-0002", lambda r: (r["defaults"].append("blocks: not checked (no catalogue for hunt)"), L.rehash(r))), "Q31", "notes"),
    ("Q31 confidence row", edit("answers", "ANS-0003", setkey("defaults", ["confidence: high (default)"])), "Q31", "problems"),
    ("Q31 odd wording", edit("answers", "ANS-0003", lambda r: r["defaults"].append("made up")), "Q31", "notes"),
    ("Q31 asked-by note", edit(Q, "ASQ-0010", lambda r: (r["gap_notes"].append("asked-by not stated"), L.rehash(r))), "Q31", "notes"),
    ("Q31 kind note missing", edit(Q, "ASQ-0010", setkey("gap_notes", ["why not stated: the question names no blocker"], True)), "Q31", "notes"),
    ("Q31 why note missing", edit(Q, "ASQ-0010", setkey("gap_notes", ["kind not in the known list, kept as other"], True)), "Q31", "notes"),
    # Q32, Q33
    ("Q32 assignment", edit("assignments", "ASG-0001", setkey("question", "ASQ-0099")), "Q32", "problems"),
    ("Q32 answer", edit("answers", "ANS-0001", setkey("question", "ASQ-0099")), "Q32", "problems"),
    ("Q33 decision answer", edit("decisions", "DEC-0001", setkey("answer", "ANS-0099")), "Q33", "problems"),
    ("Q33 decision question", edit("decisions", "DEC-0001", setkey("question", "ASQ-0099")), "Q33", "problems"),
    ("Q33 decision other question", edit("decisions", "DEC-0001", setkey("question", "ASQ-0005")), "Q33", "notes"),
    # Q35: evidence entries are hashes or locators
    ("Q35 url", edit("answers", "ANS-0003", lambda r: r["evidence"].append("https://example.org/x")), "Q35", "problems"),
    ("Q35 path", edit("answers", "ANS-0003", lambda r: r["evidence"].append("/etc/passwd")), "Q35", "problems"),
    ("Q35 home path", edit("answers", "ANS-0003", lambda r: r["evidence"].append("~/notes")), "Q35", "problems"),
    ("Q35 windows path", edit("answers", "ANS-0003", lambda r: r["evidence"].append("C:\\logs\\a")), "Q35", "problems"),
    ("Q35 host", edit("answers", "ANS-0003", lambda r: r["evidence"].append("files.example.com")), "Q35", "problems"),
    ("Q35 upper hash", edit("answers", "ANS-0003", lambda r: r["evidence"].append("A" * 64)), "Q35", "notes"),
    # Q36: replaces
    ("Q36 missing target", edit(Q, "ASQ-0009", setkey("replaces", "ASQ-0077", True)), "Q36", "problems"),
    ("Q36 itself", edit(Q, "ASQ-0009", setkey("replaces", "ASQ-0009", True)), "Q36", "problems"),
    ("Q36 not an id", edit(Q, "ASQ-0009", setkey("replaces", "T1003", True)), "Q36", "problems"),
    ("Q36 cycle", edit(Q, "ASQ-0007", setkey("replaces", "ASQ-0009", True)), "Q36", "problems"),
    ("Q36 two replace one", add_record(Q, "ASQ-0011", new_question(11, replaces="ASQ-0007")), "Q36", "notes"),
    # Q39: no float
    ("Q39 float", edit("answers", "ANS-0001", setkey("confidence", 0.5)), "FILE", "problems"),
    # Q40, Q41
    ("Q40 no item sha", edit(Q, "ASQ-0001", rowkey(0, "item_sha256", None)), "Q40", "problems"),
    ("Q40 no catalogue", edit(Q, "ASQ-0001", rowkey(0, "catalogue", None)), "Q40", "problems"),
    ("Q40 not that library", edit(Q, "ASQ-0001", lambda r: (r.__setitem__("blocks", ["clear:T1003.001"]),
                                                            r["block_checks"][0].__setitem__("ref", "clear:T1003.001"),
                                                            L.rehash(r))), "Q40", "problems"),
    ("Q40 item not in the snapshot", edit(Q, "ASQ-0001", lambda r: (r.__setitem__("blocks", ["hunt:T0000"]),
                                                                    r["block_checks"][0].__setitem__("ref", "hunt:T0000"),
                                                                    L.rehash(r))), "Q40", "problems"),
    ("Q40 item sha not the snapshot's", edit(Q, "ASQ-0001", rowkey(0, "item_sha256", "2" * 64)), "Q40", "problems"),
    ("Q41 unchecked with item sha", edit(Q, "ASQ-0003", rowkey(0, "item_sha256", "2" * 64)), "Q41", "problems"),
    ("Q40 one row for each entry", edit(Q, "ASQ-0001", setkey("block_checks", [], True)), "Q40", "problems"),
    ("Q40 row of another entry", edit(Q, "ASQ-0001", rowkey(0, "ref", "hunt:T1053.005")), "Q40", "problems"),
    ("Q40 block form", edit(Q, "ASQ-0005", lambda r: (r.__setitem__("blocks", ["nocolon"]),
                                                      r.__setitem__("block_checks", [L.unchecked("nocolon", "an entry is not of the form <token>:<id>")]),
                                                      r.__setitem__("defaults", r["defaults"] + ["blocks: not checked (an entry is not of the form <token>:<id>)"]),
                                                      L.rehash(r))), "Q40", "notes"),
    ("Q41 no reason", edit(Q, "ASQ-0003", rowkey(0, "reason", None)), "Q41", "problems"),
    ("Q41 reason in another wording", edit(Q, "ASQ-0003", rowkey(0, "reason", "it was not found")), "Q41", "notes"),
    ("Q41 stray gap note", edit(Q, "ASQ-0003", lambda r: (r["gap_notes"].append("names no item of the clear catalogue"), L.rehash(r))), "Q41", "notes"),
]


class OneBreak(Base):
    def test_each_invariant_fires_on_a_one_break_mutation(self):
        for name, mutation, code, kind in CASES:
            with self.subTest(name):
                self.expect(mutation(L.records()), code, kind)


class Files(Base):
    def put(self, sub, name, text):
        recs = L.records()
        path = self.folder(recs)
        with open(os.path.join(path, sub, name), "w", encoding="utf-8") as fh:
            fh.write(text)
        return path

    def test_unreadable_files_are_problems(self):
        for text in ("{not json", "[1]", '{"a":1,"a":2}', '{"x": NaN}', '{"x": 1.5}'):
            with self.subTest(text):
                problems, _ = lint.check_folder(self.put(Q, "ASQ-0020.json", text), [self.snap_path])
                self.assertTrue(any(p.startswith("FILE ") for p in problems), problems)

    def test_a_wrong_schema_is_a_problem(self):
        recs = L.mutated(L.records(), Q, "ASQ-0005", setkey("schema", "asq-question/2"))
        self.assertTrue(any(p.startswith("SCHEMA ") for p in self.lint(recs)[0]))

    def test_a_missing_required_key_is_a_problem(self):
        for key in ("kind", "priority", "blocks", "due", "created", "content_hash", "replaces", "text", "answerable-by"):
            with self.subTest(key):
                self.assertTrue(any(p.startswith("SCHEMA ") for p in self.lint(L.mutated(L.records(), Q, "ASQ-0005", delkey(key)))[0]))

    def test_an_unknown_key_changes_no_hash_and_is_a_note(self):
        recs = L.records()
        recs["answers"]["ANS-0001"]["extra"] = "added by hand"
        recs["questions"]["ASQ-0005"]["extra"] = 1
        problems, notes = self.lint(recs)
        self.assertEqual(problems, [])
        self.assertEqual(len([n for n in notes if "unknown key" in n]), 2)
        self.assertEqual(lint.derive_states(self.folder(recs), L.AS_OF), L.EXPECTED_STATES)

    def test_a_file_with_another_name_is_not_read(self):
        path = self.put(Q, "notes.txt", "hello")
        problems, notes = lint.check_folder(path, [self.snap_path])
        self.assertEqual(problems, [])
        self.assertTrue(any("not a record name" in n for n in notes))

    def test_a_record_folder_that_is_a_file(self):
        path = self.folder(L.records())
        os.remove(os.path.join(path, "answers", "ANS-0001.json"))
        os.rmdir  # noqa
        import shutil
        shutil.rmtree(os.path.join(path, "decisions"))
        with open(os.path.join(path, "decisions"), "w") as fh:
            fh.write("x")
        self.assertTrue(any(p.startswith("FILE ") for p in lint.check_folder(path)[0]))

    def test_a_symlinked_record_is_a_problem(self):
        path = self.folder(L.records())
        target = os.path.join(path, "questions", "ASQ-0005.json")
        os.replace(target, os.path.join(self.work, "elsewhere.json"))
        os.symlink(os.path.join(self.work, "elsewhere.json"), target)
        self.assertTrue(any(p.startswith("FILE ") for p in lint.check_folder(path, [self.snap_path])[0]))


class Snapshots(Base):
    def test_a_changed_item_is_a_stale_note_not_a_problem(self):
        other = L.snapshot(item_sha=L.sha("the item changed"))
        other["content_sha256"] = L.sha("a later snapshot")
        problems, notes = self.lint(L.records(), [self.snap(other)])
        self.assertEqual(problems, [])
        self.assertTrue(any(n.startswith("Q42") and "stale" in n for n in notes), notes)

    def test_a_vanished_item_is_a_stale_note(self):
        other = L.snapshot()
        other["items"] = other["items"][1:]
        other["content_sha256"] = L.sha("a later snapshot")
        problems, notes = self.lint(L.records(), [self.snap(other)])
        self.assertEqual(problems, [])
        self.assertTrue(any("no longer in the hunt catalogue" in n for n in notes), notes)

    def test_another_snapshot_of_the_same_item_is_a_note(self):
        other = L.snapshot()
        other["version"] = "0.2.0"
        problems, notes = self.lint(L.records(), [self.snap(other)])
        self.assertEqual(problems, [])
        self.assertTrue(any(n.startswith("Q42") for n in notes))

    def test_an_unreadable_or_foreign_snapshot_is_a_note_and_counts_as_not_supplied(self):
        bad = os.path.join(self.work, "bad.json")
        with open(bad, "w") as fh:
            fh.write("{")
        foreign = self.snap({"schema": "something/1", "library": "hunt", "items": []})
        for cat in (bad, foreign, os.path.join(self.work, "missing.json")):
            with self.subTest(cat):
                problems, notes = self.lint(L.records(), [cat])
                self.assertEqual(problems, [])
                self.assertTrue(any("snapshot" in n for n in notes))
                self.assertTrue(any(n.startswith("Q42") and "staleness is not known" in n for n in notes))

    def test_a_snapshot_that_is_not_a_plain_token_library_is_not_used(self):
        doc = L.snapshot()
        doc["library"] = "../evil"
        problems, notes = self.lint(L.records(), [self.snap(doc)])
        self.assertEqual(problems, [])
        self.assertTrue(any("not a library-catalogue/1" in n for n in notes))

    def test_a_parsed_snapshot_is_accepted(self):
        self.assertEqual(self.lint(L.records(), [L.snapshot()]), ([], []))


class States(Base):
    def states(self, recs, as_of=L.AS_OF):
        return lint.derive_states(self.folder(recs), as_of)

    def test_no_as_of_means_nothing_is_expired(self):
        s = self.states(L.records(), None)
        self.assertEqual(s["ASQ-0006"], "answered")
        self.assertNotIn("expired", s.values())

    def test_a_bad_as_of_is_refused(self):
        with self.assertRaises(ValueError):
            self.states(L.records(), "yesterday")

    def test_a_stale_decision_counts_for_nothing(self):
        recs = L.mutated(L.records(), "decisions", "DEC-0001", setkey("answer_sha256", "0" * 64))
        recs = L.mutated(recs, "decisions", "DEC-0005", setkey("answer_sha256", "0" * 64))
        self.assertEqual(self.states(recs, None)["ASQ-0001"], "answered")
        recs = L.mutated(L.records(), "decisions", "DEC-0001", setkey("answer_sha256", "0" * 64))
        self.assertEqual(self.states(recs, None)["ASQ-0001"], "rejected-stated", "the older live rejection now wins")

    def test_a_stale_answer_counts_for_nothing(self):
        recs = L.mutated(L.records(), Q, "ASQ-0001", setkey("why", "A new why.", True))
        self.assertEqual(self.states(recs, None)["ASQ-0001"], "open")

    def test_the_later_date_wins_then_the_higher_number(self):
        recs = L.mutated(L.records(), "decisions", "DEC-0005", setkey("date", "2026-05-01"))
        self.assertEqual(self.states(recs, None)["ASQ-0001"], "rejected-stated")
        recs = L.mutated(L.records(), "decisions", "DEC-0003", setkey("date", "2026-04-02"))
        self.assertEqual(self.states(recs)["ASQ-0002"], "rejected-stated")
        recs = L.mutated(L.records(), "decisions", "DEC-0002", setkey("date", "2026-04-02"))
        self.assertEqual(self.states(recs)["ASQ-0002"], "accepted-stated")
        recs = L.mutated(L.records(), "decisions", "DEC-0003", setkey("date", "2026-03-31"))
        self.assertEqual(self.states(recs)["ASQ-0002"], "accepted-stated")

    def test_expired_comes_before_answered_and_after_accepted(self):
        recs = L.records()
        recs["questions"]["ASQ-0003"]["due"] = "2026-01-01"
        L.rehash(recs["questions"]["ASQ-0003"])
        for a in ("ANS-0003",):
            recs["answers"][a]["question_sha256"] = recs["questions"]["ASQ-0003"]["content_hash"]
        s = self.states(recs)
        self.assertEqual(s["ASQ-0003"], "expired")
        recs["questions"]["ASQ-0001"]["due"] = "2026-01-01"
        L.rehash(recs["questions"]["ASQ-0001"])
        recs["answers"]["ANS-0001"]["question_sha256"] = recs["questions"]["ASQ-0001"]["content_hash"]
        for d in ("DEC-0001", "DEC-0005"):
            recs["decisions"][d]["answer_sha256"] = L.sha(recs["answers"]["ANS-0001"])
        self.assertEqual(self.states(recs)["ASQ-0001"], "accepted-stated")

    def test_a_due_date_equal_to_as_of_is_not_expired(self):
        self.assertEqual(self.states(L.records(), "2026-01-15")["ASQ-0006"], "answered")
        self.assertEqual(self.states(L.records(), "2026-01-16")["ASQ-0006"], "expired")

    def test_standing_and_null_never_expire(self):
        s = self.states(L.records(), "2099-01-01")
        self.assertEqual(s["ASQ-0004"], "assigned")
        self.assertEqual(s["ASQ-0010"], "open")

    def test_one_open_answer_makes_it_answered_even_beside_a_rejection(self):
        recs = L.records()
        extra = L.answer(6, recs["questions"]["ASQ-0002"], "Another view.", date="2026-02-09")
        recs["answers"][extra["id"]] = extra
        self.assertEqual(self.states(recs)["ASQ-0002"], "answered")

    def test_all_rejected_gives_rejected_stated_and_one_accept_gives_accepted(self):
        recs = L.records()
        recs["decisions"]["DEC-0002"]["decision"] = "reject"
        recs["decisions"]["DEC-0002"]["reason"] = "No."
        self.assertEqual(self.states(recs)["ASQ-0002"], "rejected-stated")

    def test_a_replaced_question_is_superseded_whatever_else_it_holds(self):
        self.assertEqual(self.states(L.records())["ASQ-0007"], "superseded")

    def test_an_added_field_cannot_raise_a_state(self):
        recs = L.records()
        recs["questions"]["ASQ-0005"]["state"] = "accepted-stated"
        recs["answers"]["ANS-0003"]["accepted"] = True
        s = self.states(recs)
        self.assertEqual(s["ASQ-0005"], "open")
        self.assertEqual(s["ASQ-0003"], "answered")

    def test_a_decision_with_a_word_that_is_not_accept_or_reject_counts_for_nothing(self):
        recs = L.mutated(L.records(), "decisions", "DEC-0001", setkey("decision", "accepted"))
        recs = L.mutated(recs, "decisions", "DEC-0005", setkey("decision", "rejected"))
        self.assertEqual(self.states(recs, None)["ASQ-0001"], "answered")


class Command(Base):
    def run_main(self, argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = lint.main(argv)
        return code, out.getvalue()

    def test_exit_codes(self):
        clean = self.folder(L.records())
        self.assertEqual(self.run_main(["--data", clean, "--catalogue", self.snap_path, "--as-of", L.AS_OF])[0], 0)
        self.assertEqual(self.run_main(["--data", clean])[0], 3)
        bad = self.folder(L.mutated(L.records(), Q, "ASQ-0005", setkey("state", "open")))
        self.assertEqual(self.run_main(["--data", bad])[0], 1)
        self.assertEqual(self.run_main(["--data", os.path.join(self.work, "none")])[0], 2)
        self.assertEqual(self.run_main(["--nonsense"])[0], 2)

    def test_json_output(self):
        clean = self.folder(L.records())
        code, out = self.run_main(["--data", clean, "--catalogue", self.snap_path, "--json"])
        self.assertEqual((code, json.loads(out)), (0, {"ok": True, "problems": [], "notes": []}))

    def test_as_of_bad_is_a_problem(self):
        clean = self.folder(L.records())
        self.assertEqual(self.run_main(["--data", clean, "--catalogue", self.snap_path, "--as-of", "soon"])[0], 1)

    def test_runs_as_a_module(self):
        clean = self.folder(L.records())
        done = subprocess.run([sys.executable, "-B", "-m", "asqlib.lint", "--data", clean, "--catalogue", self.snap_path,
                               "--as-of", L.AS_OF, "--json"], cwd=ROOT, capture_output=True, timeout=60,
                              env={"PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": ROOT})
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue(json.loads(done.stdout)["ok"])


class Answers(Base):
    def setUp(self):
        super().setUp()
        self.path = self.folder(L.records())

    def check(self, doc, as_of=L.AS_OF):
        return lint.check_answer(doc, self.path, as_of)

    def codes(self, doc, **kw):
        return {p.split(" ")[0] for p in self.check(doc, **kw)}

    def good(self):
        return L.envelope("get", {"id": "ASQ-0001", "state": "accepted-stated"}, notes=[lint.STATED_NOTE])

    def test_a_good_answer_is_clean(self):
        self.assertEqual(self.check(self.good()), [])
        self.assertEqual(self.check(json.dumps(self.good())), [])

    def test_the_envelope(self):
        for key in ("schema", "library", "version", "command", "ok", "private", "notes", "cut"):
            doc = self.good()
            del doc[key]
            with self.subTest(key):
                self.assertIn("Q27", self.codes(doc))
        self.assertIn("Q27", self.codes("{"))
        self.assertIn("Q27", self.codes([1]))
        doc = self.good()
        doc["ok"] = "yes"
        self.assertIn("Q27", self.codes(doc))
        doc = self.good()
        doc["data"] = 3
        self.assertIn("Q27", self.codes(doc))

    def test_an_unknown_id_is_an_error_with_a_code(self):
        err = L.envelope("get", ok=False, error={"code": "unknown-id", "message": "no such id"})
        del err["data"]
        self.assertEqual(self.check(err), [])
        err["error"]["code"] = "nope"
        self.assertIn("Q28", self.codes(err))
        del err["error"]
        self.assertIn("Q28", self.codes(err))

    def test_state_shown_equals_derived(self):
        doc = L.envelope("list", {"items": [{"id": "ASQ-0001", "state": "open"}]}, notes=[lint.STATED_NOTE])
        self.assertIn("Q08", self.codes(doc))
        doc = L.envelope("list", {"items": [{"id": "ASQ-0006", "state": "expired"}, {"id": "ASQ-0003", "state": "answered"}]})
        self.assertEqual(self.check(doc), [])
        doc = L.envelope("list", {"items": [{"id": "ASQ-0006", "state": "assigned"}]})
        self.assertIn("Q08", self.codes(doc))

    def test_without_as_of_the_notes_say_expiry_was_not_checked(self):
        doc = L.envelope("list", {"items": [{"id": "ASQ-0005", "state": "open"}]})
        self.assertIn("Q08", self.codes(doc, as_of=None))
        doc["notes"].append("expiry was not checked: no --as-of")
        self.assertEqual(self.check(doc, as_of=None), [])

    def test_a_stated_decision_never_shown_without_the_word(self):
        doc = L.envelope("get", {"id": "ASQ-0001", "state": "accepted-stated"})
        self.assertIn("Q10", self.codes(doc))
        doc = L.envelope("get", {"id": "ASQ-0002", "state": "rejected-stated"}, notes=["something else"])
        self.assertIn("Q10", self.codes(doc))
        doc = L.envelope("get", {"id": "DEC-0001", "decision": "accept", "answer": "ANS-0001",
                                 "answer_sha256": L.sha(L.records()["answers"]["ANS-0001"])})
        self.assertIn("Q10", self.codes(doc))

    def test_reserved_words_are_never_a_state(self):
        for word in ("accepted", "rejected"):
            doc = L.envelope("get", {"id": "ASQ-0001", "state": word}, notes=[lint.STATED_NOTE])
            self.assertIn("Q10", self.codes(doc))

    def test_a_stale_decision_or_answer_is_shown_with_a_note(self):
        stale = {"id": "DEC-0001", "decision": "accept", "answer": "ANS-0001", "answer_sha256": "0" * 64}
        self.assertIn("Q25", self.codes(L.envelope("get", stale)))
        self.assertNotIn("Q25", self.codes(L.envelope("get", stale, notes=[lint.STALE_DECISION_NOTE])))
        ans = {"id": "ANS-0001", "question": "ASQ-0001", "question_sha256": "0" * 64, "suggested": True}
        self.assertIn("Q43", self.codes(L.envelope("get", ans)))
        self.assertNotIn("Q43", self.codes(L.envelope("get", ans, notes=["stale: the answer was written against another question"])))

    def test_an_unaccepted_or_model_answer_is_shown_with_suggested(self):
        for aid in ("ANS-0003", "ANS-0005"):
            doc = L.envelope("get", {"id": aid, "text": "x"})
            with self.subTest(aid):
                self.assertIn("Q13", self.codes(doc))
            doc = L.envelope("get", {"id": aid, "text": "x", "label": "suggested"})
            self.assertNotIn("Q13", self.codes(doc))
        doc = L.envelope("get", {"id": "ANS-0003", "label": "stated"}, notes=[lint.STATED_NOTE])
        self.assertIn("Q44", self.codes(doc))

    def test_answer_status_agrees_with_the_derived_state(self):
        doc = L.envelope("export", {"items": [{"id": "ASQ-0003", "answer_status": "stated"}]}, notes=[lint.STATED_NOTE])
        self.assertIn("Q13", self.codes(doc))
        doc = L.envelope("export", {"items": [{"id": "ASQ-0002", "answer_status": "suggested"}]})
        self.assertEqual(self.check(doc), [])
        doc = L.envelope("export", {"items": [{"id": "ASQ-0001", "answer_status": "suggested"}]})
        self.assertIn("Q13", self.codes(doc))
        doc = L.envelope("export", {"items": [{"id": "ASQ-0001", "answer_status": "maybe"}]})
        self.assertIn("Q13", self.codes(doc))

    def test_trust_words(self):
        for word in ("reviewed", "tested"):
            doc = L.envelope("get", {"id": "ASQ-0005", "trust_status": word})
            self.assertIn("Q12", self.codes(doc))
        doc = L.envelope("get", {"id": "ASQ-0005", "trust_status": "trusted"})
        self.assertIn("Q12", self.codes(doc))
        doc = L.envelope("get", {"id": "ASQ-0005", "trust_status": "drafted"}, notes=["expiry not checked"])
        self.assertEqual(self.check(doc, as_of=None), [])

    def test_no_path_host_user_or_clock(self):
        import getpass
        import socket
        for text in ("see /" + "home/someone/x", "in " + self.path, "at 2026-12-08T10:11:12Z", "ran at 10:11:12",
                     "by " + getpass.getuser(), "on " + socket.gethostname(), "C:\\Users\\x"):
            if len(text.split()[-1]) < 4:
                continue
            doc = L.envelope("get", {"id": "ASQ-0005", "note": text}, notes=["expiry not checked"])
            with self.subTest(text):
                self.assertIn("Q35", self.codes(doc, as_of=None))

    def test_a_traceback_and_control_characters(self):
        doc = L.envelope("get", {"x": "Traceback (most recent call last):"})
        self.assertIn("Q19", self.codes(doc))
        doc = L.envelope("get", {"x": "a\x07b"})
        self.assertIn("Q34", self.codes(doc))
        doc = L.envelope("get", {"x": "a\u200bb"})
        self.assertIn("Q34", self.codes(doc))

    def test_withheld_text(self):
        doc = L.envelope("get", {"x": "[withheld: nonsense]"}, notes=["x withheld: nonsense"])
        self.assertIn("Q18", self.codes(doc))
        doc = L.envelope("get", {"x": "[withheld: instruction]"})
        self.assertIn("Q18", self.codes(doc))
        doc = L.envelope("get", {"x": "[withheld: instruction]"}, notes=["field x was withheld: instruction"])
        self.assertEqual(self.check(doc), [])

    def test_a_cut_is_counted(self):
        doc = L.envelope("list", {"items": []}, cut=True)
        self.assertIn("Q29", self.codes(doc))
        doc = L.envelope("list", {"items": [], "more": 3}, cut=True, notes=["cut: 3 left out"])
        self.assertEqual(self.check(doc), [])
        doc = L.envelope("list", {"items": [], "more": 3}, cut=False)
        self.assertIn("Q37", self.codes(doc))
        doc = L.envelope("list", {"items": []}, cut=False, notes=["cut: 2 files not processed"])
        self.assertIn("Q37", self.codes(doc))

    def test_every_question_shown_is_stored(self):
        doc = L.envelope("get", {"id": "ASQ-0099", "state": "open"})
        self.assertIn("Q32", self.codes(doc))
        doc = L.envelope("get", {"id": "ANS-0009", "question": "ASQ-0001"})
        self.assertIn("Q32", self.codes(doc))
        doc = L.envelope("get", {"id": "ANS-0001", "question": "ASQ-0098", "label": "suggested"})
        self.assertIn("Q32", self.codes(doc))

    def test_a_checked_question_says_its_staleness_is_not_known(self):
        doc = L.envelope("get", {"id": "ASQ-0001", "state": "accepted-stated",
                                  "block_checks": L.records()["questions"]["ASQ-0001"]["block_checks"]}, notes=[lint.STATED_NOTE])
        self.assertIn("Q42", self.codes(doc))
        doc["notes"].append("staleness is not known: no snapshot")
        self.assertEqual(self.check(doc), [])

    def test_describe_reads_no_data_and_the_mcp_tools_are_read_only(self):
        doc = L.envelope("describe", {"x": "ASQ-0001"})
        self.assertIn("Q22", self.codes(doc))
        tools = [{"name": "asq_get", "command": "get", "annotations": {"readOnlyHint": True}}]
        self.assertEqual(self.check(L.envelope("describe", {"tools": tools})), [])
        for bad in ({"name": "asq_accept", "command": "accept"}, {"name": "asq_get", "command": "get", "annotations": {"readOnlyHint": False}},
                    {"name": "asq_get", "command": "get", "arguments": ["by"]}):
            with self.subTest(bad):
                self.assertIn("Q23", self.codes(L.envelope("describe", {"tools": [bad]})))
        cmds = [{"name": "ask", "action_effect": "read-only"}]
        self.assertIn("Q27", self.codes(L.envelope("describe", {"commands": cmds})))

    def test_an_unreadable_folder_raises(self):
        with self.assertRaises(lint.FolderUnreadable):
            lint.check_answer(self.good(), os.path.join(self.work, "none"))


class Context(Base):
    def setUp(self):
        super().setUp()
        self.path = self.folder(L.records())

    def codes(self, doc):
        return {p.split(" ")[0] for p in lint.check_context(doc, self.path, L.AS_OF)}

    def test_a_good_export_is_clean(self):
        self.assertEqual(lint.check_context(L.context(), self.path, L.AS_OF), [])
        self.assertEqual(lint.check_context(json.dumps(L.context()), self.path), [])

    def test_header(self):
        for key, value in (("schema", "asq-context/2"), ("library", "Hunt!"), ("version", ""), ("generated", "today")):
            doc = L.context()
            doc[key] = value
            with self.subTest(key):
                self.assertTrue(self.codes(doc))

    def test_only_that_librarys_questions(self):
        doc = L.context()
        doc["library"] = "clear"
        self.assertIn("Q27", self.codes(doc))
        doc = L.context()
        q = L.records()["questions"]["ASQ-0002"]
        a = L.records()["answers"]["ANS-0002"]
        doc["questions"].append({"id": q["id"], "kind": q["kind"], "text": q["text"], "priority": q["priority"],
                                 "answer": a["text"], "answer_status": "suggested", "answer_by": a["by"],
                                 "answer_date": a["date"], "confidence": a["confidence"], "evidence": a["evidence"]})
        self.assertIn("Q27", self.codes(doc))

    def test_marks_agree_with_derived_states(self):
        doc = L.context()
        doc["questions"][0]["answer_status"] = "suggested"
        self.assertIn("Q13", self.codes(doc))
        doc = L.context()
        doc["questions"][1]["answer_status"] = "stated"
        self.assertIn("Q13", self.codes(doc))
        doc = L.context()
        doc["questions"][1]["answer_status"] = "accepted"
        self.assertIn("Q13", self.codes(doc))

    def test_an_entry_names_a_stored_question_and_a_stored_answer(self):
        for key, value in (("id", "ASQ-0098"), ("answer", "invented"), ("answer_by", "Nobody"), ("kind", "RFI"),
                           ("priority", "low"), ("text", "other words"), ("confidence", "low"), ("evidence", ["x"])):
            doc = L.context()
            doc["questions"][0][key] = value
            with self.subTest(key):
                self.assertTrue(self.codes(doc))

    def test_entry_shape(self):
        doc = L.context()
        del doc["questions"][0]["evidence"]
        self.assertIn("Q27", self.codes(doc))
        doc = L.context()
        doc["questions"][0]["extra"] = 1
        self.assertIn("Q27", self.codes(doc))
        doc = L.context()
        doc["questions"].append(doc["questions"][0])
        self.assertIn("Q27", self.codes(doc))
        doc = L.context()
        doc["questions"] = "x"
        self.assertIn("Q27", self.codes(doc))
        doc = L.context()
        doc["questions"][0] = 5
        self.assertIn("Q27", self.codes(doc))

    def test_a_question_with_no_answer_does_not_belong(self):
        doc = L.context()
        recs = L.records()
        q = recs["questions"]["ASQ-0007"]
        doc["questions"].append({"id": q["id"], "kind": q["kind"], "text": q["text"], "priority": q["priority"],
                                 "answer": "x", "answer_status": "suggested", "answer_by": "y", "answer_date": "2026-01-01",
                                 "confidence": "low", "evidence": []})
        self.assertTrue(self.codes(doc))

    def test_a_machine_path_in_an_export(self):
        doc = L.context()
        doc["questions"][0]["evidence"] = ["/" + "home/x/y"]   # built from parts: a home path only at run time
        self.assertTrue(self.codes(doc))


if __name__ == "__main__":
    unittest.main()
