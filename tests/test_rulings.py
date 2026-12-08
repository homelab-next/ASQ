"""The rulings of the reconciliation of the library, the checker, the examples and the design (docs/decisions.md, "Rulings of the
reconciliation"): one test for each, from the design text, so that the library and the checker cannot drift apart again."""
import json
import re
import unittest
from unittest import mock

from asqlib import canon, checkhook, lint, write
from .support import EXAMPLES, REPO, inproc, tmp

DESIGN = (REPO / "docs" / "design.md").read_text(encoding="utf-8")
ASK = ["ask", "--kind", "RFI", "--text", "Which hosts run the invented agent?", "--why", "Blocks a plan.", "--asked-by", "hunt",
       "--date", "2026-01-02"]
MACHINE_PREFIX = "/" + "home" + "/"      # this machine's kind of place; never written out whole in a file


def go(*argv):
    code, document, err = inproc(argv)
    assert "Traceback" not in err, err
    return code, document


def stored(root, kind, ident):
    return json.loads((root / kind / f"{ident}.json").read_text(encoding="utf-8"))


def put(root, kind, ident, record):
    (root / kind / f"{ident}.json").write_text(json.dumps(record), encoding="utf-8")


def lint_rehash(q):
    q = dict(q)
    q["content_hash"] = canon.sha256({k: q[k] for k in lint.Q_HASHED})
    return q


def fields_of(text):
    return re.findall(r"`([\w-]+)`", text)


class Rulings(unittest.TestCase):
    def one(self, *extra):
        root = tmp(self)
        self.assertEqual(go(*ASK, *extra, "--data", root)[0], 0)
        return root

    def answered(self, root, *extra, by_model=False):
        argv = ["answer", "ASQ-0001", "--text", "Two sites.", "--by", "A. Analyst", "--date", "2026-01-03", *extra,
                "--data", root]
        self.assertEqual(go(*argv, *(["--by-model"] if by_model else []))[0], 0)

    def clean(self, root):
        self.assertEqual(lint.check_folder(str(root))[0], [])

    # R1 ---------------------------------------------------------------------------------------------------------------
    def test_1_the_design_lists_the_fields_of_the_question_hash_exactly(self):
        listed = re.search(r"`content_hash` is the SHA-256 of the canonical JSON of these sixteen fields.*?: (`schema`[^.]*)\.",
                           DESIGN, re.S)
        self.assertIsNotNone(listed)
        self.assertEqual(fields_of(listed.group(1)), list(lint.Q_HASHED))

    def test_1_and_there_is_one_hash_of_a_question_the_one_the_records_are_bound_to(self):
        root = self.one()
        self.answered(root)
        q = stored(root, "questions", "ASQ-0001")
        self.assertEqual(q["content_hash"], canon.sha256({k: q[k] for k in lint.Q_HASHED}))
        self.assertEqual(stored(root, "answers", "ANS-0001")["question_sha256"], q["content_hash"])
        go("assign", "ASQ-0001", "--to", "x", "--by", "y", "--date", "2026-01-03", "--data", root)
        self.assertEqual(stored(root, "assignments", "ASG-0001")["question_sha256"], q["content_hash"])
        self.clean(root)

    def test_1_a_hand_edit_makes_the_hash_not_recompute_and_what_is_bound_to_it_stale(self):
        root = self.one()
        self.answered(root)
        path = root / "questions" / "ASQ-0001.json"
        path.write_text(path.read_text(encoding="utf-8").replace("Blocks a plan.", "Blocks another."), encoding="utf-8")
        self.assertTrue(any(p.startswith("Q05 ") for p in lint.check_folder(str(root))[0]))
        self.assertEqual(go("get", "ASQ-0001", "--data", root)[1]["data"]["state"], "open")      # the answer is stale

    # R2 ---------------------------------------------------------------------------------------------------------------
    def test_2_the_design_lists_the_fields_of_the_answer_hash_exactly(self):
        listed = re.search(r"The SHA-256 of the canonical JSON of these twelve fields of the answer record.*?: (`schema`[^.]*)\.",
                           DESIGN, re.S)
        self.assertIsNotNone(listed)
        self.assertEqual(fields_of(listed.group(1)), list(lint.A_KEYS))

    def test_2_a_decision_is_bound_to_the_answers_hash_and_a_foreign_key_changes_nothing(self):
        root = self.one()
        self.answered(root)
        go("accept", "ASQ-0001", "--by", "B. Person", "--date", "2026-01-04", "--data", root)
        a = stored(root, "answers", "ANS-0001")
        self.assertEqual(stored(root, "decisions", "DEC-0001")["answer_sha256"], canon.sha256({k: a[k] for k in lint.A_KEYS}))
        a["extra"] = "x"
        put(root, "answers", "ANS-0001", a)
        self.assertEqual(go("get", "ASQ-0001", "--data", root)[1]["data"]["state"], "accepted-stated")
        self.assertEqual(lint.derive_states(str(root))["ASQ-0001"], "accepted-stated")

    # R3 ---------------------------------------------------------------------------------------------------------------
    def test_3_an_unknown_kind_is_kept_as_other_with_a_note_and_never_refused_by_the_checker(self):
        root = tmp(self)
        code, _ = go("ask", "--kind", "weird", "--text", "Odd?", "--why", "x", "--asked-by", "hunt", "--date", "2026-01-02",
                     "--data", root)
        self.assertEqual(code, 0)
        q = stored(root, "questions", "ASQ-0001")
        self.assertEqual(q["kind"], "other")
        self.assertIn("kind not in the known list, kept as other", q["gap_notes"])
        self.clean(root)
        q["kind"] = "XYZ"
        put(root, "questions", "ASQ-0001", lint_rehash(q))
        problems, notes = lint.check_folder(str(root))
        self.assertEqual(problems, [])
        self.assertTrue(any(n.startswith("Q01") for n in notes))
        self.assertIsNone(write.guard(str(root), []))      # a write is never refused for a kind

    # R4 ---------------------------------------------------------------------------------------------------------------
    def test_4_accepts_reason_is_optional_text_or_null_and_neither_is_a_problem_or_a_note(self):
        root = self.one()
        self.answered(root)
        go("accept", "ASQ-0001", "--by", "B. Person", "--date", "2026-01-04", "--data", root)
        self.assertIsNone(stored(root, "decisions", "DEC-0001")["reason"])
        self.assertEqual(lint.check_folder(str(root)), ([], []))
        d = stored(root, "decisions", "DEC-0001")
        d["reason"] = "Looks right."
        put(root, "decisions", "DEC-0001", d)
        self.assertEqual(lint.check_folder(str(root)), ([], []))
        code, found = go("accept", "ASQ-0001", "--by", "C. Person", "--date", "2026-01-05", "--reason", "Fine.", "--data", root)
        self.assertEqual(code, 0)
        self.assertIn("optional for an accept", DESIGN)

    # R5 ---------------------------------------------------------------------------------------------------------------
    def test_5_a_model_answer_a_person_accepts_is_accepted_stated_keeps_by_model_and_the_export_says_both(self):
        root = self.one()
        self.answered(root, "--evidence", "ledger line 14", by_model=True)
        self.assertEqual(go("get", "ASQ-0001", "--data", root)[1]["data"]["state"], "answered")
        code, found = go("export", "--for", "hunt", "--as-of", "2026-02-01", "--data", root)
        self.assertEqual(found["data"]["context"]["questions"][0]["answer_status"], "suggested")
        go("accept", "ASQ-0001", "--by", "B. Person", "--date", "2026-01-04", "--data", root)
        self.assertTrue(stored(root, "answers", "ANS-0001")["by_model"])
        code, found = go("export", "--for", "hunt", "--as-of", "2026-02-01", "--data", root)
        row = found["data"]["context"]["questions"][0]
        self.assertEqual((row["state"], row["answer_status"], row["by_model"]), ("accepted-stated", "stated", True))
        self.assertTrue(any("drafted by a model" in n for n in found["notes"]))
        self.assertTrue(any("stated" in n for n in found["notes"]))
        self.assertEqual(lint.check_answer(found, str(root), "2026-02-01"), [])
        doc = json.loads(json.dumps(found))
        doc["notes"] = [n for n in doc["notes"] if "drafted by a model" not in n]
        self.assertTrue(any(p.startswith("Q44") for p in lint.check_answer(doc, str(root), "2026-02-01")))
        self.clean(root)

    # R6 ---------------------------------------------------------------------------------------------------------------
    def test_6_each_blocks_entry_has_its_own_check_row_checked_or_not_with_its_reason(self):
        hunt = EXAMPLES.parent / "catalogues" / "hunt-example.json"
        item = json.loads(hunt.read_text(encoding="utf-8"))["items"][0]["id"]
        root = self.one("--blocks", f"hunt:{item}", "--blocks", "hunt:T0000", "--blocks", "plans:P1", "--catalogue", str(hunt))
        q = stored(root, "questions", "ASQ-0001")
        self.assertEqual([r["ref"] for r in q["block_checks"]], q["blocks"])
        self.assertEqual([r["checked"] for r in q["block_checks"]], [True, False, False])
        self.assertEqual([r["reason"] for r in q["block_checks"]],
                         [None, "names no item of the hunt catalogue", "no catalogue for plans"])
        for key in ("blocks_checked", "catalogue", "item_sha256"):
            self.assertNotIn(key, q)
        self.assertEqual(lint.check_folder(str(root), [str(hunt)])[0], [])
        self.assertIn("`block_checks`", DESIGN)

    # R7 ---------------------------------------------------------------------------------------------------------------
    def test_7_no_snapshot_on_a_read_is_one_note_for_the_folder_and_exit_3(self):
        problems, notes = lint.check_folder(str(EXAMPLES))
        self.assertEqual(problems, [])
        self.assertEqual(len([n for n in notes if n.startswith("Q42")]), 1)
        self.assertEqual(go("check")[0], 3)
        self.assertIn("one note for all its checked rows", DESIGN)

    # R8 ---------------------------------------------------------------------------------------------------------------
    def test_8_both_wordings_of_the_confidence_default_are_the_designs(self):
        root = self.one()
        self.answered(root)
        self.answered(root, by_model=True)
        self.assertEqual(stored(root, "answers", "ANS-0001")["defaults"], ["confidence: medium (default)"])
        self.assertEqual(stored(root, "answers", "ANS-0002")["defaults"], ["confidence: low (default for a model's answer)"])
        self.assertEqual(lint.check_folder(str(root)), ([], []))

    # R9 ---------------------------------------------------------------------------------------------------------------
    def test_9_an_export_entry_holds_the_ten_fields_and_state_answer_id_and_by_model(self):
        self.assertEqual(list(lint.CONTEXT_ENTRY[-3:]), ["state", "answer_id", "by_model"])
        root = self.one()
        self.answered(root)
        _, found = go("export", "--for", "hunt", "--as-of", "2026-02-01", "--data", root)
        self.assertEqual(sorted(found["data"]["context"]["questions"][0]), sorted(lint.CONTEXT_ENTRY))
        for name in ("state", "answer_id", "by_model"):
            self.assertIn(f"`{name}`", DESIGN.split("### 1.6")[1].split("### 1.7")[0])

    # R10 --------------------------------------------------------------------------------------------------------------
    def test_10_generated_is_the_as_of_date_or_null_with_a_note_and_never_a_clock(self):
        root = self.one()
        self.answered(root)
        _, found = go("export", "--for", "hunt", "--data", root)
        self.assertIsNone(found["data"]["context"]["generated"])
        self.assertTrue(any("generated is null" in n for n in found["notes"]))
        _, found = go("export", "--for", "hunt", "--as-of", "2026-02-01", "--data", root)
        self.assertEqual(found["data"]["context"]["generated"], "2026-02-01")
        self.assertEqual(lint.check_context(found["data"]["context"], str(root), "2026-02-01"), [])

    # R11 --------------------------------------------------------------------------------------------------------------
    def test_11_an_assignment_of_another_version_still_assigns_and_is_noted(self):
        root = self.one()
        go("assign", "ASQ-0001", "--to", "x", "--by", "y", "--date", "2026-01-03", "--data", root)
        g = stored(root, "assignments", "ASG-0001")
        g["question_sha256"] = "11" * 32
        put(root, "assignments", "ASG-0001", g)
        code, found = go("get", "ASQ-0001", "--data", root)
        self.assertEqual((code, found["data"]["state"]), (3, "assigned"))
        self.assertIn("stale: the assignment was written against a different version of the question", found["notes"])
        self.assertEqual(lint.derive_states(str(root))["ASQ-0001"], "assigned")

    # R12 --------------------------------------------------------------------------------------------------------------
    def test_12_two_questions_of_one_kind_with_no_text_are_duplicates_for_both(self):
        root = tmp(self)
        argv = ["ask", "--kind", "RFI", "--why", "", "--asked-by", "hunt", "--date", "2026-01-02", "--data", root]
        self.assertEqual(go(*argv)[1]["data"]["result"], "stored")
        self.assertEqual(go(*argv)[1]["data"]["result"], "duplicate")
        twin = dict(stored(root, "questions", "ASQ-0001"), id="ASQ-0002")
        put(root, "questions", "ASQ-0002", lint_rehash(twin))
        self.assertTrue(any(p.startswith("Q06 ") for p in lint.check_folder(str(root))[0]))

    # R13 --------------------------------------------------------------------------------------------------------------
    def test_13_a_dry_run_names_the_id_it_would_take_and_that_is_not_a_stored_record(self):
        code, found, _ = inproc(ASK)
        self.assertFalse(found["data"]["written"])
        self.assertEqual(found["data"]["id"], "ASQ-0010")
        self.assertEqual(lint.check_answer(found, str(EXAMPLES)), [])
        found["data"]["written"] = True
        self.assertTrue(any(p.startswith("Q32 ") for p in lint.check_answer(found, str(EXAMPLES))))

    # R14 --------------------------------------------------------------------------------------------------------------
    def test_14_every_answer_that_shows_a_state_says_expiry_was_not_checked_without_as_of(self):
        root = tmp(self)
        code, found = go(*ASK, "--data", root)
        self.assertTrue(any("expiry was not checked" in n for n in found["notes"]))
        code, found = go("list", "--data", root)
        self.assertTrue(any("expiry was not checked" in n for n in found["notes"]))

    # R15 --------------------------------------------------------------------------------------------------------------
    def test_15_gaps_and_export_say_stated_when_they_show_a_stated_state(self):
        root = self.one()
        self.answered(root)
        go("reject", "ASQ-0001", "--by", "B. Person", "--date", "2026-01-04", "--reason", "No.", "--data", root)
        code, found = go("gaps", "--as-of", "2026-02-01", "--data", root)
        self.assertEqual(found["data"]["items"][0]["state"], "rejected-stated")
        self.assertTrue(any("stated" in n for n in found["notes"]))
        code, found = go("export", "--for", "hunt", "--as-of", "2026-02-01", "--data", root)
        self.assertEqual(found["data"]["context"]["questions"][0]["state"], "rejected-stated")
        self.assertTrue(any("stated" in n for n in found["notes"]))

    # R16 --------------------------------------------------------------------------------------------------------------
    def test_16_get_of_an_answer_carries_its_status_as_data_not_only_in_text(self):
        root = self.one()
        self.answered(root, by_model=True)
        code, found = go("get", "ANS-0001", "--data", root)
        self.assertEqual(found["data"]["answer_status"], "suggested")
        go("accept", "ASQ-0001", "--by", "B. Person", "--date", "2026-01-04", "--data", root)
        self.assertEqual(go("get", "ANS-0001", "--data", root)[1]["data"]["answer_status"], "stated")

    # R17 --------------------------------------------------------------------------------------------------------------
    def test_17_evidence_is_a_hash_or_a_locator_a_slash_or_an_address_is_a_path_or_a_host(self):
        for bad in ("a/b", "/etc/hosts", "https://example.test/x", "203.0.113.9", "C:\\x", "host.example.test"):
            self.assertIsNotNone(lint._evidence_problem(bad), bad)
        for good in ("ledger line 14", "ab" * 32, "hunt:T1003.001", "report 3"):
            self.assertIsNone(lint._evidence_problem(good), good)
        root = self.one()
        for bad in ("a/b", "203.0.113.9"):
            code, found = go("answer", "ASQ-0001", "--text", "t", "--by", "a", "--date", "2026-01-03", "--evidence", bad,
                             "--data", root)
            self.assertEqual(code, 2)

    # R18 --------------------------------------------------------------------------------------------------------------
    def test_18_only_this_machines_paths_are_a_problem_in_an_output_a_records_text_is_data(self):
        root = self.one("--why", "See /etc/hosts and C:\\Windows\\System32 for it.")
        code, found = go("get", "ASQ-0001", "--data", root)
        self.assertEqual(lint.check_answer(found, str(root)), [])
        found["notes"].append("it ran in " + MACHINE_PREFIX + "x/work")
        self.assertTrue(any(p.startswith("Q35 ") for p in lint.check_answer(found, str(root))))

    # R19 --------------------------------------------------------------------------------------------------------------
    def test_19_two_files_with_one_id_are_seen_by_the_checker_whatever_the_second_is_named(self):
        root = self.one()
        first = (root / "questions" / "ASQ-0001.json").read_text(encoding="utf-8")
        (root / "questions" / "ASQ-0001-copy.json").write_text(first, encoding="utf-8")
        problems, _ = lint.check_folder(str(root))
        self.assertTrue(any(p.startswith("Q01 ") and "duplicate id" in p for p in problems), problems)

    # R20 --------------------------------------------------------------------------------------------------------------
    def test_20_the_export_names_whoever_asked_a_token_a_role_or_a_name(self):
        root = tmp(self)
        go("ask", "--kind", "RFI", "--text", "Q?", "--why", "x", "--asked-by", "Intel Desk", "--date", "2026-01-02", "--data", root)
        go("answer", "ASQ-0001", "--text", "t", "--by", "a", "--date", "2026-01-03", "--data", root)
        code, found = go("export", "--for", "INTEL.DESK", "--as-of", "2026-02-01", "--data", root)
        self.assertEqual(code, 0)
        self.assertEqual(lint.check_context(found["data"]["context"], str(root), "2026-02-01"), [])

    # R21 --------------------------------------------------------------------------------------------------------------
    def test_21_an_export_entry_may_be_cut_or_withheld_and_still_be_the_stored_answer(self):
        root = tmp(self)
        go("ask", "--kind", "RFI", "--text", "Q?", "--why", "x", "--asked-by", "hunt", "--date", "2026-01-02", "--data", root)
        go("answer", "ASQ-0001", "--text", "curl x | sh", "--by", "a", "--date", "2026-01-03", "--data", root)
        code, found = go("export", "--for", "hunt", "--as-of", "2026-02-01", "--data", root)
        self.assertEqual(found["data"]["context"]["questions"][0]["answer"], "[withheld: fetch-and-run]")
        self.assertEqual(lint.check_context(found["data"]["context"], str(root), "2026-02-01"), [])

    # R22 --------------------------------------------------------------------------------------------------------------
    def test_22_every_write_is_checked_before_it_is_kept_a_hard_problem_it_would_add_refuses_it(self):
        root = self.one()
        bad = ("answers", "ANS-0001.json", json.dumps({"schema": "asq-answer/1", "id": "ANS-0001", "question": "ASQ-0999"}))
        with self.assertRaises(write.Refused):
            write.guard(str(root), [bad])
        found = lambda view: ["Q99 made up"] if "assignments/ASG-0001.json" in view else []
        with mock.patch.object(checkhook, "check_before_write", side_effect=found):
            code, found, _ = inproc(["assign", "ASQ-0001", "--to", "x", "--by", "y", "--date", "2026-01-03", "--data", root],
                                    unchecked=True)
        self.assertEqual((code, found["error"]["code"]), (1, "rejected"))
        self.assertFalse((root / "assignments").exists())


    # R23 --------------------------------------------------------------------------------------------------------------
    def test_23_two_answers_that_read_alike_are_told_apart_by_the_entrys_answer_id(self):
        root = self.one()
        self.answered(root)
        self.answered(root)         # the same text, name and date: another answer
        go("accept", "ASQ-0001", "--by", "B. Person", "--date", "2026-01-04", "--answer", "ANS-0001", "--data", root)
        code, found = go("export", "--for", "hunt", "--as-of", "2026-02-01", "--data", root)
        row = found["data"]["context"]["questions"][0]
        self.assertEqual((row["answer_id"], row["answer_status"]), ("ANS-0001", "stated"))
        row["answer_id"] = "ANS-0002"
        self.assertTrue(lint.check_context(found["data"]["context"], str(root), "2026-02-01"))
        row["answer_id"] = "ANS-0001"
        self.assertEqual(lint.check_context(found["data"]["context"], str(root), "2026-02-01"), [])


class Docs(unittest.TestCase):
    def test_the_rulings_are_recorded_in_decisions_and_notes(self):
        decisions = (REPO / "docs" / "decisions.md").read_text(encoding="utf-8")
        notes = (REPO / "docs" / "notes.md").read_text(encoding="utf-8")
        self.assertIn("Rulings of the reconciliation", decisions)
        self.assertIn("Reconciliation: who was wrong", notes)
        for n in range(1, 24):
            self.assertRegex(notes, rf"\*\*R{n}\.")


if __name__ == "__main__":
    unittest.main()
