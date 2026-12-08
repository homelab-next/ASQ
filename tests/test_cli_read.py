"""The read commands: describe, catalogue, get, list, gaps, over the shipped examples and over folders the tests build."""
import json
import unittest
from pathlib import Path

from asqlib import canon
from .records import answer, assignment, decision, put, question
from .support import REPO, inproc, run, run_json, tmp, write

HUNT = str(REPO / "asqlib" / "data" / "catalogues" / "hunt-example.json")
STATED = "stated: this decision is a claim written in a file, not an authenticated record"


class Get(unittest.TestCase):
    def test_a_question_has_its_sections_state_and_related_records(self):
        code, found, _ = run_json(["get", "ASQ-0001"])
        d = found["data"]
        self.assertEqual((code, d["kind"], d["state"], d["staleness"]), (0, "question", "answered", "not-known"))
        self.assertEqual(d["sections"], ["summary", "question", "why", "blocks"])
        self.assertEqual({(r["id"], r["word"]) for r in d["related"]}, {("ANS-0001", "suggested"), ("ASG-0001", "fresh")})
        self.assertEqual(found["trust"]["status"], "drafted")
        self.assertFalse(found["private"])

    def test_a_section_and_an_unknown_section(self):
        code, found, _ = run_json(["get", "ASQ-0001", "--section", "why"])
        self.assertEqual(found["data"]["text"], "Blocks the plan for T1003.001: no step says which hosts to hunt on.")
        code, found, _ = run_json(["get", "ASQ-0001", "--section", "nope"])
        self.assertEqual((code, found["error"]["code"]), (2, "unknown-section"))

    def test_an_accepted_question_says_stated_and_its_decision_is_a_claim(self):
        for ident in ("ASQ-0002", "ANS-0002", "DEC-0001"):
            with self.subTest(ident):
                code, found, _ = run_json(["get", ident])
                self.assertEqual(code, 0)
                self.assertIn(STATED, found["notes"])

    def test_an_unknown_id_is_exit_2_with_the_nearest(self):
        code, found, _ = run_json(["get", "ASQ-0011"])
        self.assertEqual((code, found["ok"], found["error"]["code"]), (2, False, "unknown-id"))
        self.assertEqual(found["error"]["nearest"][:1], ["ASQ-0009"])
        code, found, _ = run_json(["get", "asq-0001"])
        self.assertEqual((code, found["error"]["code"], found["error"]["nearest"][:1]), (2, "unknown-id", ["ASQ-0001"]))

    def test_a_bad_id_is_a_bad_input_not_a_traceback(self):
        for bad in ("../x", "a b", "x" * 200, "‮"):
            code, found, err = run_json(["get", bad])
            self.assertEqual((code, found["error"]["code"]), (2, "bad-input"), bad)
            self.assertNotIn("Traceback", err)

    def test_a_model_answer_is_labelled_suggested(self):
        code, found, _ = run_json(["get", "ANS-0004"])
        self.assertTrue(any(n.startswith("suggested: a model drafted") for n in found["notes"]))
        self.assertEqual(found["data"]["record"]["by_model"], True)

    def test_a_superseded_question_says_who_replaces_it(self):
        code, found, _ = run_json(["get", "ASQ-0003"])
        self.assertEqual(found["data"]["state"], "superseded")
        self.assertTrue(any(n.startswith("superseded: ASQ-0009 replaces") for n in found["notes"]))

    def test_expiry_is_said_not_checked_without_as_of(self):
        _, found, _ = run_json(["get", "ASQ-0001"])
        self.assertTrue(any(n.startswith("expiry was not checked") for n in found["notes"]))
        _, found, _ = run_json(["get", "ASQ-0001", "--as-of", "2026-12-01"])
        self.assertEqual(found["data"]["state"], "expired")
        self.assertFalse(any(n.startswith("expiry was not checked") for n in found["notes"]))

    def test_a_bad_as_of_is_exit_2(self):
        for bad in ("2026-13-01", "tomorrow", "2026-1-1"):
            code, found, _ = run_json(["get", "ASQ-0001", "--as-of", bad])
            self.assertEqual((code, found["error"]["code"]), (2, "bad-input"))

    def test_staleness_with_a_snapshot(self):
        code, found, _ = run_json(["get", "ASQ-0001", "--catalogue", HUNT])
        self.assertEqual((code, found["data"]["staleness"]), (0, "fresh"))
        gone = json.loads(Path(HUNT).read_text(encoding="utf-8"))
        gone["items"] = [i for i in gone["items"] if i["id"] != "T1003.001"]
        gone["content_sha256"] = canon.sha256({k: v for k, v in gone.items() if k != "content_sha256"})
        path = write(tmp(self), "gone.json", gone)
        code, found, _ = run_json(["get", "ASQ-0001", "--catalogue", str(path)])
        self.assertEqual((code, found["data"]["staleness"]), (3, "stale"))
        self.assertIn("stale: the item is no longer in the hunt catalogue", found["notes"])

    def test_the_private_flag_follows_the_data_folder(self):
        root = put(tmp(self), question(1))
        _, found, _ = run_json(["get", "ASQ-0001", "--data", root])
        self.assertTrue(found["private"])


class Stale(unittest.TestCase):
    def test_a_stale_answer_and_a_stale_decision_are_served_with_a_note_and_exit_3(self):
        q = question(1)
        a = answer(1, q)
        edited = dict(a, text="Changed after the decision.")
        root = put(tmp(self), q, edited, decision(1, a))
        for ident in ("ANS-0001", "DEC-0001", "ASQ-0001"):
            code, found, _ = run_json(["get", ident, "--data", root])
            self.assertEqual(code, 3, ident)
            self.assertIn("stale: the decision was written against a different version of the answer", found["notes"], ident)
        self.assertEqual(run_json(["get", "ASQ-0001", "--data", root])[1]["data"]["state"], "answered")
        changed = dict(q, why="Changed.")
        root = put(tmp(self), changed, answer(1, q), assignment(1, q))
        _, found, _ = run_json(["get", "ASQ-0001", "--data", root])
        self.assertEqual(found["data"]["state"], "assigned")      # a stale answer counts for nothing, a stale assignment assigns
        self.assertIn("stale: the answer was written against a different version of the question", found["notes"])
        self.assertIn("stale: the assignment was written against a different version of the question", found["notes"])


class List(unittest.TestCase):
    def ids(self, *argv):
        code, found, _ = run_json(["list", *argv])
        return code, [r["id"] for r in found.get("data", {}).get("items", [])], found

    def test_the_filters(self):
        self.assertEqual(self.ids("--kind", "pir")[1], ["ASQ-0001", "ASQ-0007"])
        self.assertEqual(self.ids("--kind", "other")[1], ["ASQ-0006"])
        self.assertEqual(self.ids("--state", "accepted-stated")[1], ["ASQ-0002", "ASQ-0008"])
        self.assertEqual(self.ids("--state", "expired", "--as-of", "2026-12-01")[1], ["ASQ-0001"])
        self.assertEqual(self.ids("--priority", "critical")[1], ["ASQ-0004"])
        self.assertEqual(self.ids("--for-library", "HUNT")[1], ["ASQ-0001", "ASQ-0002", "ASQ-0003", "ASQ-0007", "ASQ-0009"])
        self.assertEqual(self.ids("--answerable-by", "network-owner")[1], ["ASQ-0002"])
        self.assertEqual(self.ids("--query", "weekends rota")[1], ["ASQ-0008"])
        self.assertEqual(self.ids("--kind", "pir", "--state", "open")[1], [])
        self.assertEqual(self.ids("--limit", "2")[1], ["ASQ-0001", "ASQ-0002"])

    def test_a_cut_is_counted(self):
        code, ids, found = self.ids("--limit", "2")
        self.assertEqual((found["cut"], found["data"]["more"], found["data"]["total"]), (True, 7, 9))

    def test_a_bad_filter_is_exit_2_naming_the_words(self):
        for argv in (["--state", "accepted"], ["--priority", "urgent"], ["--limit", "0"], ["--limit", "x"], ["--query", " "],
                     ["--kind", "a b"]):
            code, _, found = self.ids(*argv)
            self.assertEqual((code, found["error"]["code"]), (2, "bad-input"), argv)

    def test_a_row_has_the_fields_a_reader_needs(self):
        _, _, found = self.ids("--kind", "ccir")
        self.assertEqual(found["data"]["items"][0], {
            "id": "ASQ-0004", "kind": "CCIR", "title": "Which accounts are exempt from the lockout rule?", "status": "skeleton",
            "state": "assigned", "priority": "critical", "due": "2099-12-31", "asked-by": "clear",
            "answerable-by": "identity-owner"})

    def test_the_stated_note_and_staleness_notes(self):
        _, _, found = self.ids("--catalogue", HUNT)
        self.assertIn(STATED, found["notes"])
        self.assertIn("ASQ-0007: stale: the target content has changed since this question was written", found["notes"])
        code, _, found = self.ids("--catalogue", HUNT)
        self.assertEqual(code, 3)

    def test_text_form(self):
        code, out, _ = run(["list", "--state", "assigned"])
        self.assertEqual(code, 0)
        self.assertIn("ASQ-0004  CCIR  assigned  skeleton  Which accounts are exempt", out)


class Gaps(unittest.TestCase):
    def test_no_answer_and_expired(self):
        code, found, _ = run_json(["gaps", "--as-of", "2026-12-01"])
        self.assertEqual(code, 0)
        rows = {r["id"]: r["type"] for r in found["data"]["items"]}
        self.assertEqual(rows, {"ASQ-0001": "expired", "ASQ-0004": "no-answer", "ASQ-0005": "no-answer",
                                "ASQ-0006": "no-answer", "ASQ-0009": "no-answer"})
        self.assertEqual(set(found["data"]["items"][0]), {"id", "kind", "title", "state", "priority", "due", "answerable-by",
                                                          "type"})
        _, found, _ = run_json(["gaps"])
        self.assertEqual(sorted(r["id"] for r in found["data"]["items"]), ["ASQ-0004", "ASQ-0005", "ASQ-0006", "ASQ-0009"])

    def test_a_stale_question_is_a_gap_row_with_a_snapshot(self):
        code, found, _ = run_json(["gaps", "--catalogue", HUNT])
        self.assertEqual(code, 3)
        self.assertIn({"ASQ-0007": "question-stale"}.popitem(), [(r["id"], r["type"]) for r in found["data"]["items"]])


class Catalogue(unittest.TestCase):
    def test_every_record_is_an_item_and_the_hash_recomputes(self):
        code, out, _ = run(["catalogue", "--json"])
        found = json.loads(out)
        self.assertEqual(code, 0)
        self.assertEqual(len(found["items"]), 9 + 2 + 6 + 4)
        self.assertEqual({i["kind"] for i in found["items"]}, {"question", "assignment", "answer", "decision"})
        body = {k: v for k, v in found.items() if k != "content_sha256"}
        self.assertEqual(canon.sha256(body), found["content_sha256"])

    def test_exit_3_when_a_part_is_rejected(self):
        root = put(tmp(self), question(1))
        write(root, "questions/junk.json", "not json")
        code, out, err = run(["catalogue", "--json", "--data", str(root)])
        self.assertEqual(code, 3)
        self.assertIn("left out", err)


class Folder(unittest.TestCase):
    def test_a_damaged_folder_is_served_with_exit_3(self):
        root = put(tmp(self), question(1))
        write(root, "questions/ASQ-0002.json", "not json")
        code, found, _ = run_json(["list", "--data", root])
        self.assertEqual(code, 3)
        self.assertTrue(any(n.startswith("left out:") for n in found["notes"]))

    def test_a_folder_that_is_not_there_is_exit_2(self):
        code, found, _ = run_json(["list", "--data", tmp(self) / "missing"])
        self.assertEqual((code, found["error"]["code"]), (2, "bad-input"))

    def test_a_command_line_that_cannot_be_read_is_exit_2_with_json(self):
        for argv in (["nope", "--json"], ["get", "--json"], ["list", "--bogus", "--json"], ["list", "--limit", "--json"]):
            code, out, err = run(argv)
            found = json.loads(out)
            self.assertEqual((code, found["error"]["code"]), (2, "unknown-argument"), argv)

    def test_a_tab_is_a_space_in_a_text(self):
        q = question(1, text="two\twords")
        root = put(tmp(self), q)
        _, found, _ = run_json(["get", "ASQ-0001", "--data", root])
        self.assertEqual(found["data"]["title"], "two words")

    def test_a_text_that_imitates_the_placeholder_is_withheld(self):
        root = put(tmp(self), question(1, text="the [withheld: wipe] marker"))
        _, found, _ = run_json(["get", "ASQ-0001", "--data", root])
        self.assertEqual(found["data"]["title"], "[withheld: obscured]")


if __name__ == "__main__":
    unittest.main()
