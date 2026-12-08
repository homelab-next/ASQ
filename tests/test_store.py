"""The store: records read field by field from a closed list; what cannot be read is left out and counted; no path is shown."""
import os
import unittest

from asqlib import store
from .records import answer, put, question
from .support import tmp, write


class Reading(unittest.TestCase):
    def test_a_folder_that_is_not_there_is_an_error(self):
        with self.assertRaises(store.DataFolderError):
            store.read(str(tmp(self) / "missing"))

    def test_an_empty_folder_reads_empty(self):
        s = store.read(str(tmp(self)))
        self.assertEqual((s.ids(), s.notes, s.next_id("question")), ([], [], "ASQ-0001"))

    def test_the_next_id_is_the_highest_plus_one_and_a_gap_is_kept(self):
        root = put(tmp(self), question(1), question(4))
        s = store.read(str(root))
        self.assertEqual(s.next_id("question"), "ASQ-0005")
        write(root, "questions/ASQ-0009.json", "not json")
        self.assertEqual(store.read(str(root)).next_id("question"), "ASQ-0010")      # the name of a file left out counts

    def test_two_files_with_one_id_serve_neither(self):
        root = put(tmp(self), question(1))
        write(root, "questions/copy.json", question(1))
        s = store.read(str(root))
        self.assertEqual(s.records["question"], {})
        self.assertIn("duplicate id: ASQ-0001 appears in two files", s.notes)
        self.assertEqual(s.duplicates["question"], {"ASQ-0001"})

    def test_what_cannot_be_read_is_left_out_with_a_reason_that_names_no_path(self):
        root = tmp(self)
        write(root, "questions/a.json", "{nope")
        write(root, "questions/b.json", [1, 2])
        write(root, "questions/c.json", {"schema": "other/1", "id": "ASQ-0003"})
        write(root, "questions/d.json", {"schema": "asq-question/1", "id": "x"})
        write(root, "questions/e.txt", "x")
        write(root, "questions/f.json", b"\xff\xfe")
        write(root, "questions/g.json", '{"schema": "asq-question/1", "id": "ASQ-0007", "id": "ASQ-0007"}')
        os.symlink(root / "questions" / "a.json", root / "questions" / "link.json")
        s = store.read(str(root))
        self.assertEqual(s.ids(), [])
        self.assertEqual(s.left_out, 8)
        self.assertTrue(all(str(root) not in n for n in s.notes), s.notes)

    def test_a_missing_or_mistyped_field_is_read_as_its_default_and_noted(self):
        root = tmp(self)
        record = question(1)
        del record["why"]
        record["priority"] = "urgent"
        record["blocks"] = "not a list"
        record["due"] = "tomorrow"
        write(root, "questions/ASQ-0001.json", record)
        s = store.read(str(root))
        f = s.get("question", "ASQ-0001").fields
        self.assertEqual((f["why"], f["priority"], f["blocks"], f["due"]), ("", "normal", [], None))
        self.assertEqual(len(s.notes), 4)

    def test_defaults_and_gap_notes_may_be_absent_with_no_note(self):
        root = tmp(self)
        record = question(1)
        del record["defaults"], record["gap_notes"]
        write(root, "questions/ASQ-0001.json", record)
        self.assertEqual(store.read(str(root)).notes, [])

    def test_an_unknown_key_is_reported_and_ignored_and_does_not_change_the_hash(self):
        root = tmp(self)
        plain = store.read(str(put(root, question(1)))).get("question", "ASQ-0001").sha256
        other = tmp(self)
        s = store.read(str(put(other, dict(question(1), state="accepted-stated"))))
        self.assertEqual(s.get("question", "ASQ-0001").sha256, plain)
        self.assertEqual(len(s.notes), 1)
        self.assertNotIn("state", s.get("question", "ASQ-0001").fields)

    def test_a_checked_claim_without_proof_is_not_believed(self):
        root = put(tmp(self), question(1, blocks=["hunt:T1"], block_checks=[
            {"ref": "hunt:T1", "checked": True, "catalogue": None, "item_sha256": None, "reason": None}]))
        s = store.read(str(root))
        self.assertEqual(s.get("question", "ASQ-0001").fields["block_checks"], [])
        self.assertEqual(len(s.notes), 1)

    def test_an_oversize_file_is_left_out(self):
        root = tmp(self)
        write(root, "answers/ANS-0001.json", b"{" + b" " * (1 << 20) + b"}")
        s = store.read(str(root))
        self.assertEqual((s.ids(), s.left_out), ([], 1))


if __name__ == "__main__":
    unittest.main()
