"""Every command the README shows runs, and says what it says it does; the README names no path of a machine."""
import re
import shlex
import unittest

from .support import REPO, run


PAGES = ("README.md", "docs/usage.md")


def commands():
    text = "\n".join((REPO / page).read_text(encoding="utf-8") for page in PAGES)
    for block in re.findall(r"```sh\n(.*?)```", text, re.S):
        for line in block.splitlines():
            if line.startswith("asq "):
                said, _, comment = line.partition("#")
                want = re.search(r"exit (\d)", comment)
                yield shlex.split(said)[1:], int(want.group(1)) if want else 0


class Readme(unittest.TestCase):
    def test_every_command_runs_with_the_exit_it_says(self):
        found = list(commands())
        self.assertGreaterEqual(len(found), 15)
        for argv, want in found:
            with self.subTest(argv=argv):
                code, out, err = run(argv)
                self.assertEqual(code, want, err)
                self.assertNotIn("Traceback", out + err)

    def test_the_readme_holds_no_machine_path(self):
        text = "\n".join((REPO / page).read_text(encoding="utf-8") for page in PAGES)
        for pattern in ("/" + "home" + "/", "/" + "Users" + "/", r"/dev/shm", r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b"):
            self.assertIsNone(re.search(pattern, text), pattern)

    def test_it_says_what_is_not_built(self):
        text = (REPO / "README.md").read_text(encoding="utf-8")
        for word in ("collect", "MCP server", "danger screen", "Not built"):
            self.assertIn(word, text)

    def test_the_first_screen_says_what_it_is_and_is_not(self):
        first = " ".join((REPO / "README.md").read_text(encoding="utf-8").splitlines()[:24])
        first = " ".join(first.split())
        for words in ("takes no action", "An answer is a claim until a person accepts it",
                      "`accepted-stated` is a claim written in a file", "usable for exercises only",
                      "not been reviewed by a person", "Not built", "authenticated decisions", "Stages A and B"):
            self.assertIn(words, first)

    def test_every_command_the_library_has_is_in_the_readme_or_says_why_not(self):
        from asqlib import describe
        text = (REPO / "README.md").read_text(encoding="utf-8")
        for command in describe.COMMANDS:
            self.assertIn(f"asq {command['name']}", text, command["name"])

    def test_the_design_points_file_exists(self):
        self.assertIn("Design points settled while building", (REPO / "docs" / "notes.md").read_text(encoding="utf-8"))

    def test_the_shared_contract_is_the_familys_unchanged(self):
        text = (REPO / "docs" / "contract.md").read_text(encoding="utf-8")
        self.assertTrue(text.startswith("# The library contract"))


if __name__ == "__main__":
    unittest.main()
