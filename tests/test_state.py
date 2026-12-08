"""The derived state table, in the order of docs/decisions.md: superseded, accepted-stated, expired, answered, rejected-stated,
assigned, open. Nothing computed is stored; a hand edit cannot raise a state."""
import unittest

from asqlib import state, store
from .records import answer, assignment, decision, put, question
from .support import tmp


def derive(root, as_of=None):
    return state.derive(store.read(str(root)), as_of)


class Table(unittest.TestCase):
    def folder(self, *records):
        return put(tmp(self), *records)

    def test_each_state(self):
        q = {n: question(n) for n in range(1, 8)}
        a2, a3, a4, a5 = answer(1, q[2]), answer(2, q[3]), answer(3, q[4]), answer(4, q[5])
        root = self.folder(*q.values(), a2, a3, a4, a5, decision(1, a2), decision(2, a4, "reject"), assignment(1, q[5]),
                           assignment(2, q[6]), question(8, replaces="ASQ-0007"))
        d = derive(root)
        self.assertEqual([d.state[f"ASQ-000{n}"] for n in range(1, 9)],
                         ["open", "accepted-stated", "answered", "rejected-stated", "answered", "assigned", "superseded",
                          "open"])

    def test_the_order_of_the_table_is_the_decisions_order(self):
        # superseded beats accepted-stated
        q = question(1, due="2026-01-01")
        a = answer(1, q)
        root = self.folder(q, a, decision(1, a), question(2, replaces="ASQ-0001"))
        self.assertEqual(derive(root, "2026-06-01").state["ASQ-0001"], "superseded")
        # accepted-stated beats expired
        root = self.folder(q, a, decision(1, a))
        self.assertEqual(derive(root, "2026-06-01").state["ASQ-0001"], "accepted-stated")
        # expired beats answered, rejected-stated and assigned
        for extra in ([a], [a, decision(1, a, "reject")], [assignment(1, q)], []):
            with self.subTest(len(extra)):
                self.assertEqual(derive(self.folder(q, *extra), "2026-06-01").state["ASQ-0001"], "expired")
        # answered beats rejected-stated: one answer rejected, one with no decision
        b = answer(2, q)
        root = self.folder(q, a, b, decision(1, a, "reject"))
        self.assertEqual(derive(root).state["ASQ-0001"], "answered")
        # rejected-stated beats assigned
        root = self.folder(q, a, decision(1, a, "reject"), assignment(1, q))
        self.assertEqual(derive(root).state["ASQ-0001"], "rejected-stated")

    def test_expiry_needs_as_of_and_a_date_before_it(self):
        for due, as_of, want in (("2026-01-01", None, "open"), ("2026-01-01", "2026-01-01", "open"),
                                 ("2026-01-01", "2026-01-02", "expired"), ("standing", "2099-01-01", "open"),
                                 (None, "2099-01-01", "open")):
            with self.subTest(due=due, as_of=as_of):
                self.assertEqual(derive(self.folder(question(1, due=due)), as_of).state["ASQ-0001"], want)

    def test_an_answer_of_another_version_of_the_question_counts_for_nothing(self):
        q = question(1)
        a = answer(1, q)
        a["question_sha256"] = "00" * 32
        d = derive(self.folder(q, a, decision(1, a)))
        self.assertEqual(d.state["ASQ-0001"], "open")
        self.assertEqual(d.stale_answers("ASQ-0001"), ["ANS-0001"])
        self.assertEqual(d.standing["DEC-0001"], "stale")

    def test_a_stale_decision_counts_for_nothing_and_the_answer_stays_answered(self):
        q = question(1)
        a = answer(1, q)
        old = decision(1, a)
        edited = dict(a, text="Changed after the decision.")
        d = derive(self.folder(q, edited, old))
        self.assertEqual((d.state["ASQ-0001"], d.standing["DEC-0001"]), ("answered", "stale"))

    def test_the_later_date_then_the_higher_number_wins(self):
        q = question(1)
        a = answer(1, q)
        for decisions, want, winner in (
                ([decision(1, a, "accept", "2026-02-01"), decision(2, a, "reject", "2026-01-01")], "accepted-stated", "DEC-0001"),
                ([decision(1, a, "accept", "2026-01-01"), decision(2, a, "reject", "2026-02-01")], "rejected-stated", "DEC-0002"),
                ([decision(1, a, "accept", "2026-01-01"), decision(2, a, "reject", "2026-01-01")], "rejected-stated", "DEC-0002")):
            with self.subTest(want=want, winner=winner):
                d = derive(self.folder(q, a, *decisions))
                self.assertEqual((d.state["ASQ-0001"], d.winner["ANS-0001"].id), (want, winner))
                self.assertEqual(sorted(v for v in d.standing.values()), ["counts", "outweighed"])

    def test_a_hand_added_state_field_changes_nothing(self):
        q = question(1)
        before = derive(self.folder(q)).state["ASQ-0001"]
        for key, value in (("state", "accepted-stated"), ("trust_status", "tested"), ("stale", False)):
            hacked = dict(q, **{key: value})
            d = derive(self.folder(hacked))
            self.assertEqual(d.state["ASQ-0001"], before)
            self.assertEqual(d.trust(d.store.get("question", "ASQ-0001")), "skeleton")

    def test_a_models_answer_is_not_accepted_without_a_decision(self):
        q = question(1)
        a = answer(1, q, by_model=True, confidence="low")
        d = derive(self.folder(q, a))
        self.assertEqual((d.state["ASQ-0001"], d.answer_status(d.store.get("answer", "ANS-0001"))), ("answered", "suggested"))

    def test_an_assignment_of_another_version_still_assigns_and_is_noted(self):
        q = question(1)
        g = assignment(1, q, question_sha256="11" * 32)
        self.assertEqual(derive(self.folder(q, g)).state["ASQ-0001"], "assigned")

    def test_orphans_and_self_replacement_are_noted_not_raised(self):
        q = question(1, replaces="ASQ-0001")
        d = derive(self.folder(q, question(2, replaces="ASQ-0099"), answer(1, question(3)), assignment(1, question(4))))
        self.assertEqual({k: v for k, v in d.state.items()}, {"ASQ-0001": "open", "ASQ-0002": "open"})
        self.assertEqual(len(d.notes), 4)

    def test_trust_is_never_above_drafted(self):
        q = question(1)
        a = answer(1, q)
        d = derive(self.folder(q, a, decision(1, a)))
        for record in d.store.records["question"].values():
            self.assertIn(d.trust(record), ("skeleton", "drafted"))
        self.assertEqual(d.trust(d.store.get("answer", "ANS-0001")), "drafted")


if __name__ == "__main__":
    unittest.main()
