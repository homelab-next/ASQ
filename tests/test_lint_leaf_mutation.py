"""Every leaf of every record of the clean folder, changed one at a time (a new value, a wrong type, the key or entry
deleted), must be refused or noted by the checker, or sit on the short allow-list below with its reason."""
import copy
import json
import os
import unittest

from asqlib import lint
from . import lintdata as L


def leaves(value, path=()):
    """Every path to a leaf: a scalar, an empty container, or any entry (a key or a list item) that can be deleted."""
    if isinstance(value, dict) and value:
        for k in sorted(value):
            yield from leaves(value[k], path + (k,))
    elif isinstance(value, list) and value:
        for i in range(len(value)):
            yield from leaves(value[i], path + (i,))
    else:
        yield path


def get(rec, path):
    for p in path:
        rec = rec[p]
    return rec


def new_value(old):
    if isinstance(old, bool):
        return not old
    if isinstance(old, int):
        return old + 1
    if isinstance(old, str):
        return old + "~"
    if old is None:
        return "x"
    return ["x"] if isinstance(old, dict) else {"x": 1}


def wrong_type(old):
    if isinstance(old, str):
        return 7
    if isinstance(old, bool):
        return "true"
    if isinstance(old, int):
        return "1"
    if old is None:
        return 5
    return "x"


def apply(rec, path, how):
    parent = get(rec, path[:-1])
    last = path[-1]
    if how == "delete":
        del parent[last]
        return
    old = parent[last]
    parent[last] = new_value(old) if how == "change" else wrong_type(old)


def allowed(sub, path, how, rec, recs):
    """The allow-list: what no stored record repeats, so that the design gives the checker no way to tell."""
    pat = ".".join("*" if isinstance(p, int) else p for p in path)
    if sub == "assignments" and pat in ("to", "by", "date", "due") and how == "change":
        return "an assignment's free values: nothing hashes or repeats them, and a changed one is another valid value"
    if sub == "assignments" and pat == "due" and how == "delete":
        return "an assignment's due is read as null when absent"
    if sub == "decisions" and pat in ("by", "reason", "date") and how == "change":
        return "a decision's person, free reason or date: nothing repeats them (a date can only reorder a rival decision)"
    if sub == "answers":
        bound = [d for d in recs["decisions"].values() if d["answer"] == rec["id"]]
        list_entry = pat in ("evidence.*", "gap_notes.*", "defaults.*")
        if not bound and pat in ("text", "by", "by_model", "date", "confidence") and how == "change" \
                or not bound and list_entry and how in ("change", "delete"):
            return "an answer no decision is bound to: no other record repeats its content"
    return None


class LeafMutation(unittest.TestCase):
    def setUp(self):
        self.work = L.tmp(self)

    def test_every_leaf_is_covered_or_allow_listed(self):
        folder = os.path.join(self.work, "f")
        recs = L.clean(folder)
        snap = os.path.join(self.work, "s.json")
        L.write_snapshot(snap)
        self.assertEqual(lint.check_folder(folder, [snap]), ([], []))
        missed, tried, used = [], 0, {}
        for sub, items in recs.items():
            for rid, rec in items.items():
                target = os.path.join(folder, sub, rid + ".json")
                for path in leaves(rec):
                    for how in ("change", "type", "delete"):
                        mutant = copy.deepcopy(rec)
                        try:
                            apply(mutant, path, how)
                        except (KeyError, IndexError):
                            continue
                        with open(target, "w", encoding="utf-8") as fh:
                            json.dump(mutant, fh, sort_keys=True)
                        got = lint.check_folder(folder, [snap])
                        tried += 1
                        if got == ([], []):
                            why = allowed(sub, path, how, rec, recs)
                            if why:
                                used[why] = used.get(why, 0) + 1
                            else:
                                missed.append((sub, rid, ".".join(map(str, path)), how))
                with open(target, "w", encoding="utf-8") as fh:
                    json.dump(rec, fh, sort_keys=True)
        self.assertGreater(tried, 400)
        self.assertEqual(missed, [])
        self.assertLessEqual(len(used), 5, "the allow-list is short")

    def test_the_allow_list_entries_really_are_undetectable(self):
        # an allow-list entry the checker in fact catches would hide a gap in the list's reasons: pin them
        folder = os.path.join(self.work, "f")
        recs = L.clean(folder)
        cases = [("decisions", "DEC-0002", "by"), ("decisions", "DEC-0003", "reason"), ("assignments", "ASG-0001", "to")]
        for sub, rid, field in cases:
            rec = dict(recs[sub][rid])
            rec[field] = (rec[field] or "") + "~"
            with open(os.path.join(folder, sub, rid + ".json"), "w", encoding="utf-8") as fh:
                json.dump(rec, fh)
            self.assertEqual(lint.check_folder(folder, [L.snapshot()]), ([], []), (rid, field))
            with open(os.path.join(folder, sub, rid + ".json"), "w", encoding="utf-8") as fh:
                json.dump(recs[sub][rid], fh)


if __name__ == "__main__":
    unittest.main()
