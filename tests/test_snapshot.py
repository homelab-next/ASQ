"""Catalogue snapshots are read as HOSTILE data: schema first, a plain-token library, only library, version, content_sha256 and
each item's id and sha256 are used, the hash must recompute, caps are counted."""
import unittest

from asqlib import snapshot
from asqlib.files import Unreadable
from . import snapshots as s
from .support import tmp, write


class Read(unittest.TestCase):
    def read(self, value, name="a.json"):
        return snapshot.read(str(write(tmp(self), name, value)))

    def bad(self, value, said):
        with self.assertRaises(Unreadable) as caught:
            self.read(value)
        self.assertIn(said, str(caught.exception))

    def test_a_good_snapshot_gives_ids_and_hashes_only(self):
        one = self.read(s.doc("hunt", [("T1", "11" * 32), ("T2", "22" * 32)]))
        self.assertEqual((one.library, one.version, one.ids), ("hunt", "0.1.0", {"T1": "11" * 32, "T2": "22" * 32}))

    def test_what_is_refused(self):
        self.bad("nope", "is not JSON")
        self.bad("[1]", "is not an object")
        self.bad(s.doc(schema="x/1"), "does not say schema")
        self.bad(s.doc(library="a b"), "not a plain token")
        self.bad(s.doc(version="x" * 101), "no version")
        self.bad(s.seal({**s.doc(), "items": "x"}), "no list of items")
        self.bad(s.doc(content_sha256="zz"), "not a sha256")
        self.bad(s.doc(content_sha256="00" * 32), "not the hash of its content")
        self.bad('{"schema": "library-catalogue/1", "schema": "library-catalogue/1"}', "is not JSON")
        self.bad('{"a": NaN}', "is not JSON")

    def test_unusable_items_are_skipped_and_counted_and_an_id_twice_matches_neither(self):
        doc = s.seal(s.doc("hunt", [("T1", "11" * 32)]))
        doc["items"] += [{"id": "Tа", "sha256": "11" * 32}, {"id": "T3", "sha256": "bad"}, 5,
                         {"id": "T1", "sha256": "22" * 32}, {"id": "T4", "sha256": "44" * 32}]
        doc = s.seal(doc)
        one = self.read(doc)
        self.assertEqual(sorted(one.ids), ["T4"])
        self.assertEqual(one.skipped, 5)

    def test_a_long_item_list_is_cut_and_counted(self):
        one = self.read(s.doc("hunt", [(f"T{n}", "11" * 32) for n in range(20001)]))
        self.assertEqual((len(one.ids), one.cut), (20000, 1))


class Many(unittest.TestCase):
    def test_a_file_that_cannot_be_read_counts_as_not_supplied(self):
        d = tmp(self)
        snaps = snapshot.load([str(write(d, "a.json", "nope")), str(write(d, "b.json", s.doc("hunt")))])
        self.assertTrue(snaps.problem)
        self.assertIsNotNone(snaps.get("hunt"))
        self.assertTrue(any("catalogue 1 (a.json): is not JSON" in n for n in snaps.notes))

    def test_two_snapshots_of_one_library_use_none(self):
        d = tmp(self)
        snaps = snapshot.load([str(write(d, "a.json", s.doc("hunt"))), str(write(d, "b.json", s.doc("HUNT", version="2")))])
        self.assertIsNone(snaps.get("hunt"))
        self.assertTrue(any("two snapshots for hunt" in n for n in snaps.notes))

    def test_more_than_100_files_are_cut_and_counted(self):
        snaps = snapshot.load([f"/nonexistent/{n}.json" for n in range(103)])
        self.assertTrue(snaps.cut)
        self.assertIn("cut: 3 catalogue files not processed", snaps.notes)
        self.assertLessEqual(len(snaps.notes), 21)

    def test_staleness_of_a_checked_question(self):
        d = tmp(self)
        snaps = snapshot.load([str(write(d, "a.json", s.doc("hunt", [("T1", "22" * 32)])))])
        def row(**kw):
            return {"ref": "hunt:T1", "checked": True, "item_sha256": "11" * 32, "reason": None,
                    "catalogue": {"library": "hunt", "version": "0.1.0", "content_sha256": "aa" * 32}, **kw}
        q = {"block_checks": [row()]}
        self.assertEqual(snaps.staleness(q)[0], "stale")
        self.assertEqual(snaps.staleness({"block_checks": [row(item_sha256="22" * 32)]})[0], "fresh")
        self.assertEqual(snaps.staleness({"block_checks": [row(ref="hunt:T9")]})[0], "stale")
        self.assertEqual(snaps.staleness({"block_checks": [row(item_sha256="22" * 32), row(ref="hunt:T9")]})[0], "stale")
        self.assertEqual(snaps.staleness({"block_checks": [row(ref="hunt:T1 T9", item_sha256="22" * 32)]})[0], "fresh")
        self.assertEqual(snapshot.load([]).staleness(q)[0], "not-known")
        self.assertEqual(snaps.staleness({"block_checks": [row(checked=False, catalogue=None, item_sha256=None, reason="x")]})[0],
                         "not-applicable")


if __name__ == "__main__":
    unittest.main()
