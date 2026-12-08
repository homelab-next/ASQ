"""Writing: once, whole, atomically; the checker hook is called with the folder as it would be before every write, and a
problem it names refuses the write (exit 1) and writes nothing. The hook is the independent checker (asqlib/lint.py)."""
import json
import os
import unittest
from unittest import mock

from asqlib import checkhook, write
from .support import inproc, tmp, write as put_file


class Once(unittest.TestCase):
    def test_a_record_is_written_whole_and_never_over_another(self):
        root = tmp(self)
        path = write.folder(str(root), "questions")
        write.once(path, "ASQ-0001.json", "one")
        with self.assertRaises(FileExistsError):
            write.once(path, "ASQ-0001.json", "two")
        self.assertEqual((root / "questions" / "ASQ-0001.json").read_text(), "one")
        self.assertEqual(os.listdir(path), ["ASQ-0001.json"])      # no temporary file is left

    def test_a_link_or_a_file_in_place_of_a_folder_is_refused(self):
        root = tmp(self)
        (root / "questions").write_text("x")
        with self.assertRaises(write.FolderError):
            write.folder(str(root), "questions")
        os.symlink(root, root / "answers")
        with self.assertRaises(write.FolderError):
            write.folder(str(root), "answers")


class Hook(unittest.TestCase):
    ARGS = ["ask", "--kind", "RFI", "--text", "Which hosts?", "--why", "x", "--asked-by", "hunt", "--date", "2026-01-02"]

    def test_it_runs_the_checker_over_the_folder_as_it_would_be(self):
        self.assertEqual(checkhook.check_before_write({}), [])
        found = checkhook.check_before_write({"questions/ASQ-0001.json": "{}"})
        self.assertTrue(found and all(isinstance(line, str) for line in found))
        self.assertTrue(any(line.startswith("SCHEMA") for line in found), found)

    def test_it_is_called_with_the_folder_as_it_would_be_before_the_write(self):
        root = tmp(self)
        seen = []
        with mock.patch.object(checkhook, "check_before_write", side_effect=lambda view: seen.append(dict(view)) or []):
            code, found, _ = inproc([*self.ARGS, "--data", root])
        self.assertEqual(code, 0)
        self.assertEqual(len(seen), 1)       # when it finds nothing, once
        self.assertIn("questions/ASQ-0001.json", seen[0])
        self.assertEqual(json.loads(seen[0]["questions/ASQ-0001.json"])["id"], "ASQ-0001")

    def test_it_is_called_before_every_write_command(self):
        root = tmp(self)
        calls = []
        with mock.patch.object(checkhook, "check_before_write", side_effect=lambda view: calls.append(1) or []):
            inproc([*self.ARGS, "--data", root])
            inproc(["assign", "ASQ-0001", "--to", "x", "--by", "y", "--date", "2026-01-03", "--data", root])
            inproc(["answer", "ASQ-0001", "--text", "t", "--by", "y", "--date", "2026-01-03", "--data", root])
            inproc(["accept", "ASQ-0001", "--by", "y", "--date", "2026-01-03", "--data", root])
        self.assertEqual(len(calls), 4)

    def test_a_problem_it_names_refuses_the_write_and_nothing_is_written(self):
        root = tmp(self)
        found = lambda view: ["Q99: a problem"] if "questions/ASQ-0001.json" in view else []
        with mock.patch.object(checkhook, "check_before_write", side_effect=found):
            code, found, _ = inproc([*self.ARGS, "--data", root])
            self.assertEqual((code, found["error"]["code"], found["error"]["problems"]), (1, "rejected", ["Q99: a problem"]))
        self.assertEqual(os.listdir(root), [])

    def test_a_problem_the_folder_already_had_does_not_refuse_every_write(self):
        root = tmp(self)
        put_file(root, "questions/junk.json", "x")
        with mock.patch.object(checkhook, "check_before_write", return_value=["an old problem"]):
            code, found, _ = inproc([*self.ARGS, "--data", root])
        self.assertEqual(code, 3)       # the folder holds a note (a file left out), the write is served
        put_file(root, "answers/ANS-0001.json", "{")        # a damaged folder is still written to, and `asq check` says so
        code, found, _ = inproc(["ask", "--kind", "RFI", "--text", "A second question?", "--why", "x", "--asked-by", "hunt",
                                 "--date", "2026-01-03", "--data", root], unchecked=True)
        self.assertEqual(code, 3)
        self.assertEqual(inproc(["check", "--data", root], unchecked=True)[0], 1)
        self.assertTrue((root / "questions" / "ASQ-0001.json").is_file())

    def test_the_hook_is_never_called_by_a_read_or_a_dry_run(self):
        with mock.patch.object(checkhook, "check_before_write", side_effect=AssertionError("called")):
            self.assertEqual(inproc(["list"])[0], 0)
            self.assertEqual(inproc(self.ARGS)[0], 0)      # no --data: a dry run


if __name__ == "__main__":
    unittest.main()
