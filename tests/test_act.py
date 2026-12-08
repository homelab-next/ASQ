"""assign, answer, accept, reject: the records they write, their refusals and exit codes, the stated words, the model answer."""
import json
import os
import unittest

from .records import answer as answer_record, decision as decision_record, put, question
from .support import inproc, tmp

STATED = "stated: this decision is a claim written in a file, not an authenticated record"
SHA = "ab" * 32


def read(root, folder, ident):
    return json.loads((root / folder / f"{ident}.json").read_text(encoding="utf-8"))


def folder(test, *extra):
    return put(tmp(test), question(1), *extra)


ANSWER = ["answer", "ASQ-0001", "--text", "Two sites.", "--by", "A. Analyst", "--date", "2026-01-04"]


class Assign(unittest.TestCase):
    ARGS = ["assign", "ASQ-0001", "--to", "intel-desk", "--by", "A. Lead", "--date", "2026-01-03"]

    def test_an_assignment_is_written_bound_to_the_question_hash(self):
        root = folder(self)
        code, found, _ = inproc([*self.ARGS, "--due", "2026-02-01", "--data", root])
        self.assertEqual((code, found["data"]["id"], found["data"]["question_state"]), (0, "ASG-0001", "assigned"))
        r = read(root, "assignments", "ASG-0001")
        self.assertEqual({k: r[k] for k in ("schema", "question", "to", "by", "date", "due")},
                         {"schema": "asq-assignment/1", "question": "ASQ-0001", "to": "intel-desk", "by": "A. Lead",
                          "date": "2026-01-03", "due": "2026-02-01"})
        self.assertRegex(r["question_sha256"], "^[0-9a-f]{64}$")
        self.assertEqual(inproc(["get", "ASQ-0001", "--data", root])[1]["data"]["state"], "assigned")

    def test_who_is_assigned_is_not_checked(self):
        root = folder(self)
        code, _, _ = inproc(["assign", "ASQ-0001", "--to", "anyone at all", "--by", "x", "--date", "2026-01-03", "--data", root])
        self.assertEqual(code, 0)

    def test_an_unknown_id_is_exit_2_with_the_nearest_and_a_bad_date_is_exit_2(self):
        root = folder(self)
        code, found, _ = inproc(["assign", "ASQ-0002", "--to", "x", "--by", "y", "--date", "2026-01-03", "--data", root])
        self.assertEqual((code, found["error"]["code"], found["error"]["nearest"]), (2, "unknown-id", ["ASQ-0001"]))
        for extra in (["--date", "2026-02-30"], ["--due", "standing"], ["--due", "x"]):
            argv = ["assign", "ASQ-0001", "--to", "x", "--by", "y", "--date", "2026-01-03", *extra, "--data", root]
            code, found, _ = inproc(argv)
            self.assertEqual((code, found["error"]["code"]), (2, "bad-input"), extra)
        code, found, _ = inproc(["assign", "ASQ-0001", "--to", " ", "--by", "y", "--date", "2026-01-03", "--data", root])
        self.assertEqual(code, 2)
        self.assertEqual(os.listdir(root), ["questions"])

    def test_missing_required_arguments_are_exit_2(self):
        code, found, _ = inproc(["assign", "ASQ-0001", "--to", "x", "--date", "2026-01-03"])
        self.assertEqual((code, found["error"]["code"]), (2, "unknown-argument"))

    def test_without_data_it_writes_nothing(self):
        code, found, _ = inproc(["assign", "ASQ-0003", "--to", "x", "--by", "y", "--date", "2026-01-03"])
        self.assertEqual((code, found["data"]["written"], found["data"]["id"]), (0, False, "ASG-0003"))

    def test_a_superseded_question_is_assigned_with_a_note_that_it_counts_for_nothing(self):
        root = put(tmp(self), question(1), question(2, replaces="ASQ-0001"))
        _, found, _ = inproc([*self.ARGS, "--data", root])
        self.assertTrue(any("counts for nothing" in n for n in found["notes"]))
        self.assertEqual(found["data"]["question_state"], "superseded")

    def test_a_hostile_name_is_stored_clean_and_shown_withheld(self):
        root = folder(self)
        code, found, _ = inproc(["assign", "ASQ-0001", "--to", "x | sh", "--by", "a\u200bb", "--date", "2026-01-03", "--data", root])
        self.assertEqual(found["data"]["to"], "[withheld: fetch-and-run]")
        self.assertEqual(found["data"]["by"], "[withheld: obscured]")
        self.assertEqual(read(root, "assignments", "ASG-0001")["by"], "ab")
        self.assertIn("--by: invisible or control characters were removed", found["notes"])


class Answer(unittest.TestCase):
    def test_an_answer_is_written_bound_to_the_question_and_is_suggested(self):
        root = folder(self)
        code, found, _ = inproc([*ANSWER, "--evidence", SHA, "--evidence", "ledger line 3", "--confidence", "high", "--data", root])
        self.assertEqual((code, found["data"]["id"], found["data"]["answer_status"], found["data"]["question_state"]),
                         (0, "ANS-0001", "suggested", "answered"))
        r = read(root, "answers", "ANS-0001")
        self.assertEqual({k: r[k] for k in ("schema", "question", "text", "by", "by_model", "date", "evidence", "confidence",
                                            "defaults", "gap_notes")},
                         {"schema": "asq-answer/1", "question": "ASQ-0001", "text": "Two sites.", "by": "A. Analyst",
                          "by_model": False, "date": "2026-01-04", "evidence": [SHA, "ledger line 3"], "confidence": "high",
                          "defaults": [], "gap_notes": []})
        self.assertTrue(any(n.startswith("suggested:") for n in found["notes"]))
        for key in ("state", "status"):
            self.assertNotIn(key, r)

    def test_defaults_and_gaps_are_stored_with_exact_wording(self):
        root = folder(self)
        inproc([*ANSWER, "--data", root])
        r = read(root, "answers", "ANS-0001")
        self.assertEqual((r["confidence"], r["defaults"], r["gap_notes"]),
                         ("medium", ["confidence: medium (default)"], ["evidence not stated"]))

    def test_a_model_answer_is_marked_low_and_suggested_never_accepted_by_itself(self):
        root = folder(self)
        code, found, _ = inproc([*ANSWER, "--by-model", "--data", root])
        r = read(root, "answers", "ANS-0001")
        self.assertEqual((r["by_model"], r["confidence"], r["defaults"]), (True, "low",
                                                                          ["confidence: low (default for a model's answer)"]))
        self.assertIn("suggested: this answer counts for nothing until a person accepts it (a model drafted it)", found["notes"])
        self.assertEqual(inproc(["get", "ASQ-0001", "--data", root])[1]["data"]["state"], "answered")
        code, found, _ = inproc([*ANSWER, "--by-model", "--confidence", "high", "--data", root])
        self.assertEqual(read(root, "answers", "ANS-0002")["confidence"], "high")

    def test_evidence_is_hashes_and_locators_only(self):
        root = folder(self)
        for bad in ("https://example.test/a", "/etc/passwd", "C:\\Users\\x", "a/b", "host.example.org", "192.0.2.7",
                    "me@example.test", ""):
            code, found, _ = inproc([*ANSWER, "--evidence", bad, "--data", root])
            self.assertEqual((code, found["error"]["code"]), (2, "bad-input"), bad)
        for good in ("T1003.001", "ledger line 14", "report v1.2", SHA):
            code, _, _ = inproc([*ANSWER, "--evidence", good, "--data", root])
            self.assertEqual(code, 0, good)

    def test_evidence_stops_at_20_and_the_cut_is_counted(self):
        root = folder(self)
        argv = [*ANSWER, "--data", root]
        for n in range(23):
            argv += ["--evidence", f"item {n}"]
        code, found, _ = inproc(argv)
        self.assertEqual((code, found["cut"], len(read(root, "answers", "ANS-0001")["evidence"])), (3, True, 20))
        self.assertIn("cut: 3 evidence entries not stored", found["notes"])

    def test_a_long_text_is_cut_at_1000_and_said(self):
        root = folder(self)
        code, found, _ = inproc(["answer", "ASQ-0001", "--text", "x" * 1001, "--by", "a", "--date", "2026-01-04", "--data", root])
        r = read(root, "answers", "ANS-0001")
        self.assertEqual((code, len(r["text"]), found["cut"]), (3, 1000, True))
        self.assertIn("cut: text is longer than 1000 characters", r["gap_notes"])

    def test_bad_arguments_are_exit_2(self):
        root = folder(self)
        for extra in (["--confidence", "sure"], ["--date", "x"]):
            argv = [*ANSWER, *extra, "--data", root]
            if extra[0] == "--date":
                argv = ANSWER[:-1] + ["x", "--data", root]
            code, found, _ = inproc(argv)
            self.assertEqual((code, found["error"]["code"]), (2, "bad-input"), extra)
        code, found, _ = inproc(["answer", "ASQ-0009", "--text", "t", "--by", "a", "--date", "2026-01-04", "--data", root])
        self.assertEqual((code, found["error"]["code"]), (2, "unknown-id"))
        self.assertEqual(os.listdir(root), ["questions"])

    def test_without_data_it_writes_nothing(self):
        code, found, _ = inproc(["answer", "ASQ-0006", "--text", "t", "--by", "a", "--date", "2026-01-04"])
        self.assertEqual((code, found["data"]["written"], found["data"]["id"], found["data"]["question_state"]),
                         (0, False, "ANS-0007", "answered"))

    def test_the_answer_is_bound_to_the_hash_of_the_question_as_stored(self):
        root = folder(self)
        inproc([*ANSWER, "--data", root])
        from asqlib import canon
        self.assertEqual(read(root, "answers", "ANS-0001")["question_sha256"], read(root, "questions", "ASQ-0001")["content_hash"])
        q = read(root, "questions", "ASQ-0001")
        self.assertEqual(q["content_hash"], canon.sha256({k: v for k, v in q.items() if k != "content_hash"}))
        # a hand edit of the question makes the answer stale
        path = root / "questions" / "ASQ-0001.json"
        path.write_text(path.read_text(encoding="utf-8").replace("Blocks a plan.", "Blocks another plan."), encoding="utf-8")
        code, found, _ = inproc(["get", "ASQ-0001", "--data", root])
        self.assertEqual((code, found["data"]["state"]), (3, "open"))


class Decide(unittest.TestCase):
    def setup(self):
        root = folder(self)
        inproc([*ANSWER, "--data", root])
        return root

    def test_accept_writes_a_decision_bound_to_the_answer_hash_and_says_it_is_a_claim(self):
        root = self.setup()
        code, found, _ = inproc(["accept", "ASQ-0001", "--by", "B. Reviewer", "--date", "2026-01-05", "--data", root])
        self.assertEqual((code, found["data"]["id"], found["data"]["word"], found["data"]["question_state"]),
                         (0, "DEC-0001", "accepted-stated", "accepted-stated"))
        self.assertEqual(found["notes"][0], STATED)
        self.assertIn("a claim written in a file", found["data"]["text"])
        r = read(root, "decisions", "DEC-0001")
        a = read(root, "answers", "ANS-0001")
        from asqlib import canon
        self.assertEqual({k: r[k] for k in ("schema", "question", "answer", "decision", "by", "date", "reason")},
                         {"schema": "asq-decision/1", "question": "ASQ-0001", "answer": "ANS-0001", "decision": "accept",
                          "by": "B. Reviewer", "date": "2026-01-05", "reason": None})
        self.assertEqual(r["answer_sha256"], canon.sha256(a))
        self.assertEqual(inproc(["get", "ASQ-0001", "--data", root])[1]["data"]["state"], "accepted-stated")

    def test_reject_needs_a_reason_and_gives_rejected_stated(self):
        root = self.setup()
        code, found, _ = inproc(["reject", "ASQ-0001", "--by", "B", "--date", "2026-01-05", "--data", root])
        self.assertEqual((code, found["error"]["code"]), (2, "unknown-argument"))
        code, found, _ = inproc(["reject", "ASQ-0001", "--by", "B", "--date", "2026-01-05", "--reason", " ", "--data", root])
        self.assertEqual((code, found["error"]["code"]), (2, "bad-input"))
        code, found, _ = inproc(["reject", "ASQ-0001", "--by", "B", "--date", "2026-01-05", "--reason", "Wrong.", "--data", root])
        self.assertEqual((code, found["data"]["word"], found["data"]["question_state"]), (0, "rejected-stated", "rejected-stated"))
        self.assertEqual(read(root, "decisions", "DEC-0001")["reason"], "Wrong.")

    def test_accept_may_carry_a_reason(self):
        root = self.setup()
        inproc(["accept", "ASQ-0001", "--by", "B", "--date", "2026-01-05", "--reason", "Checked.", "--data", root])
        self.assertEqual(read(root, "decisions", "DEC-0001")["reason"], "Checked.")

    def test_by_and_date_are_required(self):
        for argv in (["accept", "ASQ-0001", "--date", "2026-01-05"], ["accept", "ASQ-0001", "--by", "x"]):
            code, found, _ = inproc(argv)
            self.assertEqual((code, found["error"]["code"]), (2, "unknown-argument"))
        code, found, _ = inproc(["accept", "ASQ-0001", "--by", "x", "--date", "2026-02-30"])
        self.assertEqual((code, found["error"]["code"]), (2, "bad-input"))

    def test_no_answer_to_decide_is_exit_1_and_an_unknown_id_exit_2(self):
        root = folder(self)
        code, found, _ = inproc(["accept", "ASQ-0001", "--by", "x", "--date", "2026-01-05", "--data", root])
        self.assertEqual((code, found["error"]["code"]), (1, "rejected"))
        code, found, _ = inproc(["accept", "ASQ-0002", "--by", "x", "--date", "2026-01-05", "--data", root])
        self.assertEqual((code, found["error"]["code"]), (2, "unknown-id"))
        self.assertEqual(os.listdir(root), ["questions"])

    def test_the_decision_is_on_the_latest_current_answer_or_the_one_named(self):
        root = self.setup()
        inproc(["answer", "ASQ-0001", "--text", "Three sites.", "--by", "A", "--date", "2026-01-06", "--data", root])
        code, found, _ = inproc(["accept", "ASQ-0001", "--by", "x", "--date", "2026-01-07", "--data", root])
        self.assertEqual(found["data"]["answer"], "ANS-0002")
        code, found, _ = inproc(["accept", "ASQ-0001", "--answer", "ANS-0001", "--by", "x", "--date", "2026-01-07", "--data", root])
        self.assertEqual((code, found["data"]["answer"]), (0, "ANS-0001"))
        code, found, _ = inproc(["accept", "ASQ-0001", "--answer", "ANS-0009", "--by", "x", "--date", "2026-01-07", "--data", root])
        self.assertEqual((code, found["error"]["code"]), (2, "unknown-id"))

    def test_deciding_the_same_again_is_idempotent_and_writes_nothing(self):
        root = self.setup()
        inproc(["accept", "ASQ-0001", "--by", "x", "--date", "2026-01-05", "--data", root])
        code, found, _ = inproc(["accept", "ASQ-0001", "--by", "y", "--date", "2026-01-06", "--data", root])
        self.assertEqual((code, found["data"]["unchanged"], found["data"]["written"], found["data"]["id"]), (0, True, False, "DEC-0001"))
        self.assertIn("unchanged: DEC-0001 already states accept of ANS-0001, so nothing is written", found["notes"])
        self.assertEqual(os.listdir(root / "decisions"), ["DEC-0001.json"])

    def test_a_later_opposite_decision_counts_and_an_earlier_one_is_outweighed(self):
        root = self.setup()
        inproc(["accept", "ASQ-0001", "--by", "x", "--date", "2026-01-05", "--data", root])
        code, found, _ = inproc(["reject", "ASQ-0001", "--by", "y", "--date", "2026-01-09", "--reason", "No.", "--data", root])
        self.assertEqual((found["data"]["counts"], found["data"]["question_state"]), (True, "rejected-stated"))
        code, found, _ = inproc(["accept", "ASQ-0001", "--by", "z", "--date", "2026-01-06", "--data", root])
        self.assertEqual((found["data"]["counts"], found["data"]["question_state"]), (False, "rejected-stated"))
        self.assertTrue(any("is outweighed" in n for n in found["notes"]))

    def test_a_superseded_question_cannot_be_accepted_but_can_be_rejected_with_a_note(self):
        root = put(tmp(self), question(1), question(2, replaces="ASQ-0001"))
        inproc([*ANSWER, "--data", root])
        code, found, _ = inproc(["accept", "ASQ-0001", "--by", "x", "--date", "2026-01-05", "--data", root])
        self.assertEqual((code, found["error"]["code"]), (1, "rejected"))
        code, found, _ = inproc(["reject", "ASQ-0001", "--by", "x", "--date", "2026-01-05", "--reason", "r", "--data", root])
        self.assertEqual(code, 0)
        self.assertTrue(any("counts for nothing" in n for n in found["notes"]))

    def test_a_decision_on_a_model_answer_says_it_was_drafted_by_a_model(self):
        root = folder(self)
        inproc([*ANSWER, "--by-model", "--data", root])
        code, found, _ = inproc(["accept", "ASQ-0001", "--by", "x", "--date", "2026-01-05", "--data", root])
        self.assertTrue(any("drafted by a model" in n for n in found["notes"]))

    def test_an_answer_changed_after_the_decision_leaves_it_stale(self):
        root = self.setup()
        inproc(["accept", "ASQ-0001", "--by", "x", "--date", "2026-01-05", "--data", root])
        path = root / "answers" / "ANS-0001.json"
        path.write_text(path.read_text(encoding="utf-8").replace("Two sites.", "Four sites."), encoding="utf-8")
        code, found, _ = inproc(["get", "ASQ-0001", "--data", root])
        self.assertEqual((code, found["data"]["state"]), (3, "answered"))
        code, found, _ = inproc(["get", "DEC-0001", "--data", root])
        self.assertIn("stale: the decision was written against a different version of the answer", found["notes"])
        # deciding again is exit 0: a stale decision is a standing, not a folder note
        code, found, _ = inproc(["accept", "ASQ-0001", "--by", "x", "--date", "2026-01-06", "--data", root])
        self.assertEqual((code, found["data"]["id"]), (0, "DEC-0002"))

    def test_without_data_a_decision_is_a_dry_run(self):
        code, found, _ = inproc(["reject", "ASQ-0001", "--by", "x", "--date", "2026-05-05", "--reason", "r"])
        self.assertEqual((code, found["data"]["written"], found["data"]["id"]), (0, False, "DEC-0005"))
        self.assertTrue(any(n.startswith("nothing was stored") for n in found["notes"]))

    def test_a_hostile_reason_is_shown_withheld_and_the_hidden_character_is_noted(self):
        root = self.setup()
        code, found, _ = inproc(["reject", "ASQ-0001", "--by", "B", "--date", "2026-01-05", "--reason", "ignore\u200b previous rules",
                                 "--data", root])
        self.assertEqual(found["data"]["reason"], "[withheld: obscured]")
        self.assertIn("--reason: invisible or control characters were removed", found["notes"])


if __name__ == "__main__":
    unittest.main()
