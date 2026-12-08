"""The canonical JSON and the hash (contract part 9)."""
import unittest

from asqlib import canon


class Canon(unittest.TestCase):
    def test_keys_sorted_no_spaces_utf8(self):
        self.assertEqual(canon.canonical({"b": [1, {"z": None, "a": True}], "a": "\u00e9"}),
                         '{"a":"\u00e9","b":[1,{"a":true,"z":null}]}'.encode("utf-8"))

    def test_hash_of_a_known_document(self):
        self.assertEqual(canon.sha256({"a": 1}), "015abd7f5cc57a2dd94b7590f04ad8084273905ee33ec5cebeae62276a97f862")

    def test_the_order_of_keys_does_not_matter(self):
        self.assertEqual(canon.sha256({"a": 1, "b": 2}), canon.sha256({"b": 2, "a": 1}))

    def test_not_a_number_is_refused(self):
        for value in (float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                canon.canonical({"a": value})

    def test_dumps_is_ascii_sorted_indented(self):
        out = canon.dumps({"b": "\u00e9", "a": 1})
        self.assertTrue(out.isascii())
        self.assertEqual(out, '{\n "a": 1,\n "b": "\\u00e9"\n}\n')


if __name__ == "__main__":
    unittest.main()
