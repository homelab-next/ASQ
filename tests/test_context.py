"""The private overlay: `asq/catalogues/<token>.json`, `asq/routing.toml` and `asq/deciders.toml` under --context or
FAMILY_PRIVATE_DIR. It adds caution and never lowers a gate; an answer that read it is private; hostile files are read as
hostile; no path of the machine is shown."""
import json
import os
import unittest

from asqlib import canon
from .support import REPO, examples_copy, run, run_json, tmp, write

HUNT = REPO / "asqlib" / "data" / "catalogues" / "hunt-example.json"
STALE = "ASQ-0007: stale: the target content has changed since this question was written"


def overlay(test, *, hunt=True, deciders=None, routing=None):
    root = tmp(test)
    write(root, "asq/README", "a private folder for the tests")
    if hunt:
        write(root, "asq/catalogues/hunt.json", HUNT.read_bytes())
    if deciders is not None:
        write(root, "asq/deciders.toml", "deciders = [" + ", ".join(json.dumps(n) for n in deciders) + "]\n")
    if routing is not None:
        write(root, "asq/routing.toml", "[routing]\n" + "".join(f'{k} = {json.dumps(v)}\n' for k, v in routing.items()))
    return root


class Snapshots(unittest.TestCase):
    def test_a_snapshot_of_the_overlay_is_used_and_the_answer_is_private(self):
        code, found, _ = run_json(["list", "--context", overlay(self)])
        self.assertEqual((code, found["private"]), (3, True))
        self.assertIn(STALE, found["notes"])
        _, without, _ = run_json(["list"])
        self.assertFalse(without["private"])
        self.assertNotIn(STALE, without["notes"])

    def test_the_command_line_wins_for_the_same_library(self):
        other = json.loads(HUNT.read_text(encoding="utf-8"))
        other["version"] = "9.9.9"
        other["items"] = [i for i in other["items"] if i["id"] != "T1543.003"]
        other["content_sha256"] = canon.sha256({k: v for k, v in other.items() if k != "content_sha256"})
        mine = write(tmp(self), "hunt.json", other)
        _, found, _ = run_json(["list", "--context", overlay(self), "--catalogue", str(mine)])
        self.assertIn("ASQ-0007: stale: the item is no longer in the hunt catalogue", found["notes"])
        self.assertNotIn(STALE, found["notes"])

    def test_the_environment_names_the_folder_and_the_argument_wins(self):
        folder = overlay(self)
        code, out, _ = run(["list", "--json"], env={"FAMILY_PRIVATE_DIR": str(folder)})
        self.assertIn(STALE, json.loads(out)["notes"])
        empty = tmp(self)
        write(empty, "asq/readme", "x")
        code, out, _ = run(["list", "--json", "--context", str(empty)], env={"FAMILY_PRIVATE_DIR": str(folder)})
        self.assertNotIn(STALE, json.loads(out)["notes"])

    def test_only_the_asq_folder_is_read(self):
        root = tmp(self)
        write(root, "catalogues/hunt.json", HUNT.read_bytes())
        write(root, "learn/catalogues/hunt.json", HUNT.read_bytes())
        write(root, "deciders.toml", 'deciders = ["Nobody"]\n')
        code, found, _ = run_json(["list", "--context", str(root)])
        self.assertTrue(any("no asq/ folder" in n for n in found["notes"]))
        self.assertNotIn(STALE, found["notes"])

    def test_describe_reads_nothing_and_stays_public(self):
        code, out, _ = run(["describe", "--json", "--context", "/nowhere/at/all"])
        self.assertEqual((code, out), (0, run(["describe", "--json"])[1]))


class Deciders(unittest.TestCase):
    def accept(self, ctx, by, data):
        return run_json(["accept", "ASQ-0001", "--by", by, "--date", "2026-05-01", "--context", str(ctx), "--data", str(data)])

    def test_a_name_that_is_not_listed_is_refused_and_nothing_is_written(self):
        data = examples_copy(self)
        before = sorted(os.listdir(data / "decisions"))
        ctx = overlay(self, hunt=False, deciders=["B. Reviewer"])
        code, found, _ = self.accept(ctx, "Somebody Else", data)
        self.assertEqual((code, found["error"]["code"]), (1, "rejected"))
        self.assertNotIn("Somebody", json.dumps(found))
        self.assertEqual(sorted(os.listdir(data / "decisions")), before)

    def test_a_listed_name_is_written_and_is_still_only_stated(self):
        data = examples_copy(self)
        code, found, _ = self.accept(overlay(self, hunt=False, deciders=["B. Reviewer"]), "  b.  REVIEWER ", data)
        self.assertEqual((code, found["data"]["word"], found["private"]), (0, "accepted-stated", True))
        self.assertTrue(any("still a claim written in a file" in n for n in found["notes"]))

    def test_no_file_means_anyone_and_a_broken_file_means_no_one(self):
        data = examples_copy(self)
        self.assertEqual(self.accept(overlay(self, hunt=False), "Anybody", data)[0], 0)
        ctx = tmp(self)
        write(ctx, "asq/deciders.toml", "deciders = [")
        data = examples_copy(self)
        self.assertEqual(self.accept(ctx, "B. Reviewer", data)[0], 1)

    def test_a_hidden_character_is_not_a_listed_name(self):
        data = examples_copy(self)
        self.assertEqual(self.accept(overlay(self, hunt=False, deciders=["B. Reviewer"]), "B. Review​er", data)[0], 1)


class Routing(unittest.TestCase):
    def test_a_different_role_is_a_note_never_a_refusal_or_a_fill(self):
        data = examples_copy(self)
        ctx = overlay(self, hunt=False, routing={"PIR": "intel-desk"})
        code, found, _ = run_json(["assign", "ASQ-0007", "--to", "somebody-else", "--by", "A", "--date", "2026-05-01",
                                   "--context", str(ctx), "--data", str(data)])
        self.assertEqual(code, 0)
        self.assertTrue(any(n.startswith("routing: the private folder names intel-desk for PIR") for n in found["notes"]))
        code, found, _ = run_json(["assign", "ASQ-0007", "--to", "INTEL-desk", "--by", "A", "--date", "2026-05-01",
                                   "--context", str(ctx), "--data", str(data)])
        self.assertFalse(any(n.startswith("routing:") for n in found["notes"]))

    def test_a_routing_file_that_cannot_be_read_is_a_note(self):
        ctx = tmp(self)
        write(ctx, "asq/routing.toml", "[[[")
        code, found, _ = run_json(["list", "--context", str(ctx)])
        self.assertEqual(code, 3)
        self.assertTrue(any("routing.toml cannot be read" in n for n in found["notes"]))


class NeverLowers(unittest.TestCase):
    def test_nothing_in_the_overlay_changes_a_state_or_makes_anything_accepted(self):
        ctx = tmp(self)
        write(ctx, "asq/state.json", {"state": "accepted", "gate": "none"})
        write(ctx, "asq/deciders.toml", 'deciders = ["B. Reviewer"]\nstate = "accepted"\n')
        write(ctx, "asq/routing.toml", '[routing]\nPIR = "x"\nstate = "accepted"\n')
        write(ctx, "asq/catalogues/hunt.json", HUNT.read_bytes())
        plain = {r["id"]: r["state"] for r in run_json(["list"])[1]["data"]["items"]}
        shown = {r["id"]: r["state"] for r in run_json(["list", "--context", str(ctx)])[1]["data"]["items"]}
        self.assertEqual(plain, shown)
        self.assertNotIn("accepted", set(shown.values()))

    def test_a_stale_question_cannot_be_made_fresh_by_the_overlay(self):
        _, got, _ = run_json(["get", "ASQ-0007", "--context", str(overlay(self))])
        self.assertEqual(got["data"]["staleness"], "stale")


class Hostile(unittest.TestCase):
    def test_hostile_files_are_notes_and_no_path_is_shown(self):
        ctx = tmp(self)
        write(ctx, "asq/catalogues/not a token.json", "{}")
        write(ctx, "asq/catalogues/clear.json", HUNT.read_bytes())        # a hunt snapshot named clear
        write(ctx, "asq/catalogues/harden.json", "not json")
        write(ctx, "asq/catalogues/x | sh.json", "{}")
        write(ctx, "asq/catalogues/notes.txt", "x")
        os.symlink(HUNT, ctx / "asq" / "catalogues" / "assess.json")
        code, found, _ = run_json(["list", "--context", str(ctx)])
        text = json.dumps(found)
        self.assertEqual(code, 3)
        self.assertNotIn(str(ctx), text)
        self.assertTrue(any("another library than its name says" in n for n in found["notes"]))
        self.assertTrue(any("symbolic link" in n for n in found["notes"]))
        self.assertTrue(any("[withheld:" in n and "x | sh" not in n for n in found["notes"]))

    def test_an_asq_folder_that_is_a_link_is_not_followed(self):
        real = overlay(self)
        ctx = tmp(self)
        os.symlink(real / "asq", ctx / "asq")
        code, found, _ = run_json(["list", "--context", str(ctx)])
        self.assertTrue(any("no asq/ folder" in n for n in found["notes"]))
        self.assertNotIn(STALE, found["notes"])

    def test_a_huge_or_odd_deciders_file_is_a_note_not_a_crash(self):
        ctx = tmp(self)
        write(ctx, "asq/deciders.toml", b"\xff\xfe" + b"x" * 100)
        code, found, _ = run_json(["accept", "ASQ-0001", "--by", "B", "--date", "2026-05-01", "--context", str(ctx),
                                   "--data", str(examples_copy(self))])
        self.assertEqual(code, 1)
        write(ctx, "asq/deciders.toml", b"x" * (70 * 1024))
        code, found, _ = run_json(["list", "--context", str(ctx)])
        self.assertTrue(any("deciders.toml" in n for n in found["notes"]))


if __name__ == "__main__":
    unittest.main()
