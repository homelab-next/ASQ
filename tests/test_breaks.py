"""The scenarios' deliberate breaks are REFUSED BY THE CHECKER (design 12.4).

Every scenario is played into a folder; then, on a copy of that folder, each break below adds or spoils records and the checker
(asqlib/lint.py, through `lint.check_folder` and through the write guard that `checkhook` wires in) must report a hard problem
the scenario's folder did not already have: a decision naming a missing answer, an answer bound to a missing question, a stored
`state`, two questions that are duplicates, a replaces cycle, a hash that does not recompute, a checked reference claiming a
catalogue it does not match, evidence that is a path or a URL, and so on. The breaks that concern what a command PRINTS (a model
answer shown as stated without a decision, a state that is not the derived one) are held against `check_answer` and
`check_context` over the same folder. A control: the same records with no break are accepted.
"""
import copy
import json
import shutil
import unittest

from asqlib import lint, scenarios, write
from .records import answer, assignment, decision, question
from .support import release, tmp

HEX = "ab" * 32


def text_of(record):
    return json.dumps(record, indent=1, sort_keys=True, ensure_ascii=True) + "\n"


FOLDER = {"ASQ": "questions", "ASG": "assignments", "ANS": "answers", "DEC": "decisions"}


def planned(*records):
    return [(FOLDER[r["id"][:3]], f"{r['id']}.json", text_of(r)) for r in records]


def world():
    """A small clean world of fresh IDs: two questions, an answer, a decision and an assignment."""
    q1, q2 = question(901, text="Which hosts run the invented agent?"), question(902, text="Who owns the invented rota?")
    a1 = answer(901, q1)
    return q1, q2, a1, decision(901, a1), assignment(901, q2)


def rehash(q):
    return question(int(q["id"][4:]), **{k: v for k, v in q.items() if k not in ("schema", "id", "content_hash")})


def spoil(record, **kw):
    return {**copy.deepcopy(record), **kw}


# (name, the invariant it must break, the records the break writes); each builds on the clean world above
def breaks():
    q1, q2, a1, d1, g1 = world()
    out = []

    def add(name, code, *records, **extra):
        out.append((name, code, planned(*records)))

    add("a decision naming a missing answer", "Q33", q1, a1, spoil(d1, answer="ANS-0999"))
    add("a decision naming a missing question", "Q33", q1, a1, spoil(d1, question="ASQ-0999"))
    add("an answer bound to a missing question", "Q32", spoil(a1, question="ASQ-0999"))
    add("an assignment naming a missing question", "Q32", spoil(g1, question="ASQ-0999"))
    add("a stored state field", "Q07", spoil(q1, state="open"))
    add("a stored state field in an answer", "Q07", q1, spoil(a1, state="accepted-stated"))
    add("a stored trust_status", "Q07", spoil(q1, trust_status="drafted"))
    add("a reviewed key (a data file cannot claim it)", "Q12", spoil(q1, reviewed=True))
    add("two questions that are duplicates", "Q06", q1, rehash(spoil(q1, id="ASQ-0902")))
    add("a replaces cycle", "Q36", rehash(spoil(q1, replaces="ASQ-0902")), rehash(spoil(q2, replaces="ASQ-0901")))
    add("a question replacing itself", "Q36", rehash(spoil(q1, replaces="ASQ-0901")))
    add("a question replacing one that is not stored", "Q36", rehash(spoil(q1, replaces="ASQ-0999")))
    add("a hash that does not recompute", "Q05", spoil(q1, content_hash="cd" * 32))
    add("a hand edit of a field after the hash was taken", "Q05", spoil(q1, why="Changed after the hash."))
    add("a checked reference claiming a catalogue of another library", "Q40",
        rehash(spoil(q1, blocks=["hunt:T1003.001"], block_checks=[
            {"ref": "hunt:T1003.001", "checked": True, "item_sha256": HEX, "reason": None,
             "catalogue": {"library": "clear", "version": "0.1.0", "content_sha256": "cd" * 32}}])))
    add("a checked reference with no item hash", "Q40",
        rehash(spoil(q1, blocks=["hunt:T1003.001"], block_checks=[
            {"ref": "hunt:T1003.001", "checked": True, "item_sha256": None, "reason": None,
             "catalogue": {"library": "hunt", "version": "0.1.0", "content_sha256": "cd" * 32}}])))
    add("one row of block_checks too few", "Q40", rehash(spoil(q1, blocks=["hunt:T1", "hunt:T2"], block_checks=[
        {"ref": "hunt:T1", "checked": False, "catalogue": None, "item_sha256": None, "reason": "no catalogue for hunt"}],
        defaults=["blocks: not checked (no catalogue for hunt)"])))
    add("evidence that is a path", "Q35", q1, spoil(a1, evidence=["/etc/hosts"]))
    add("evidence that is a URL", "Q35", q1, spoil(a1, evidence=["https://example.test/report"]))
    add("evidence that is a host address", "Q35", q1, spoil(a1, evidence=["203.0.113.9"]))
    add("a rejection with no reason", "Q11", q1, a1, spoil(d1, decision="reject", reason=None))
    add("the reserved word accepted as a decision", "SCHEMA", q1, a1, spoil(d1, decision="accepted"))
    out.append(("an id that is not the file name", "Q01", [("questions", "ASQ-0901.json", text_of(spoil(q1, id="ASQ-0555")))]))
    out.append(("an id that is not the shape", "Q01", [("questions", "ASQ-0903.json", text_of(spoil(q1, id="ASQ-5")))]))
    out.append(("two files with one ID", "Q01", [("questions", "ASQ-0901.json", text_of(q1)),
                                                 ("questions", "ASQ-0901-copy.json", text_of(q1))]))
    add("a floating-point number", "FILE", q1, spoil(a1, confidence=0.5))
    add("a control character in a text", "Q34", spoil(q1, text="bell\x07 here"))
    add("a tab in a text", "Q34", spoil(q1, text="two\tcolumns"))
    add("a text over the cap", "Q16", spoil(q1, text="x" * 1001))
    add("more than twenty blocks", "Q29", rehash(spoil(q1, blocks=[f"p:{n}" for n in range(21)])))
    add("a schema that is not the record's", "SCHEMA", spoil(q1, schema="asq-answer/1"))
    return out


def clean_world():
    return planned(*world())


class Breaks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folders = {}
        for name in scenarios.names():
            root = tmp()
            cls.addClassCleanup(release, root)
            data = root / "data"
            data.mkdir()
            scenarios.play(name, str(data))
            cls.folders[name] = data

    def copy(self, name):
        root = tmp(self)
        data = root / "data"
        shutil.copytree(self.folders[name], data)
        return data

    def new_problems(self, data, records):
        """The problems the folder with the records written into it has and the folder alone did not."""
        before, _ = lint.check_folder(str(data))
        view = write.folder_view(str(data), {f"{sub}/{name}": body for sub, name, body in records})
        after, _ = lint.check_files(view)
        return [p for p in after if p not in before]

    def test_the_control_world_is_accepted_everywhere(self):
        for name in scenarios.names():
            with self.subTest(name):
                data = self.copy(name)
                self.assertEqual(self.new_problems(data, clean_world()), [])
                write.guard(str(data), clean_world())      # no Refused

    def test_every_scenario_has_at_least_eight_breaks_and_the_checker_refuses_each(self):
        found = breaks()
        self.assertGreaterEqual(len(found), 8)
        for name in scenarios.names():
            refused = 0
            for label, code, records in found:
                with self.subTest(scenario=name, brk=label):
                    data = self.copy(name)
                    new = self.new_problems(data, records)
                    self.assertTrue(new, "the checker did not report a new hard problem")
                    self.assertTrue(any(p.startswith(code + " ") for p in new), f"{code} not in {new}")
                    with self.assertRaises(write.Refused) as refusal:
                        write.guard(str(data), records)
                    self.assertTrue(refusal.exception.problems)
                    for sub, fname, body in records:      # nothing was written by a refusal
                        self.assertFalse((data / sub / fname).exists())
                    refused += 1
            self.assertGreaterEqual(refused, 8, name)

    # the scenarios that spoil the folder by hand are refused by the checker for what they spoil; every other one lints clean
    HAND_DAMAGED = {"duplicate-id": "Q01", "stale-answer": "Q05"}

    def test_the_scenarios_own_hand_edits_are_refused_and_the_others_lint_without_a_hard_problem(self):
        for name, data in self.folders.items():
            problems, _ = lint.check_folder(str(data))
            with self.subTest(name):
                if name in self.HAND_DAMAGED:
                    self.assertTrue(any(p.startswith(self.HAND_DAMAGED[name] + " ") for p in problems), problems)
                else:
                    self.assertEqual(problems, [])

    def test_a_damaged_scenario_can_still_be_written_to(self):
        data = self.copy("duplicate-id")
        write.guard(str(data), clean_world())      # the old problem is not the write's

    def test_every_answer_over_a_scenarios_folder_goes_through_the_checker_and_shows_derived_states(self):
        from .support import inproc, shown_states
        for name, data in self.folders.items():
            for as_of in (None, "2026-12-08"):
                extra = ["--as-of", as_of] if as_of else []
                for argv in (["list"], ["gaps"], ["export", "--for", "hunt", "--as-of", as_of or "2026-12-08"]):
                    with self.subTest(scenario=name, argv=argv, as_of=as_of):
                        code, found, _ = inproc([*argv, *([] if argv[0] == "export" else extra), "--data", str(data)])
                        self.assertIn(code, (0, 1, 3))
                        if found["ok"]:
                            derived = lint.derive_states(str(data), as_of)
                            for ident, state in shown_states(found).items():
                                self.assertEqual(state, derived[ident], ident)

    # -- what a command prints ----------------------------------------------------------------------------------------

    def printed(self, name, decided=False):
        """The folder of a scenario with a model's answer on a question in it, nothing decided (or a person's accept)."""
        data = self.copy(name)
        q = question(901, text="Which hosts run the invented agent?")
        a = answer(901, q, by_model=True, confidence="low", by="draft-model")
        for sub, fname, body in planned(q, a, *([decision(901, a)] if decided else [])):
            (data / sub).mkdir(exist_ok=True)
            (data / sub / fname).write_text(body, encoding="utf-8")
        return data, q, a

    def entry(self, q, a, **kw):
        row = {"id": q["id"], "kind": q["kind"], "text": q["text"], "priority": q["priority"], "answer": a["text"],
               "answer_status": "suggested", "answer_by": a["by"], "answer_date": a["date"], "confidence": a["confidence"],
               "evidence": a["evidence"], "state": "answered", "answer_id": a["id"], "by_model": True}
        row.update(kw)
        return {"schema": "asq-context/1", "library": "hunt", "version": "0.1.0", "generated": "2026-12-08",
                "questions": [row]}

    def envelope(self, data, notes=()):
        return {"schema": "library-answer/1", "library": "asq", "version": "0.1.0", "command": "list", "ok": True,
                "private": False, "trust": None, "data": data, "notes": list(notes), "cut": False}

    def test_output_breaks_are_refused_by_check_answer_and_check_context(self):
        for name in scenarios.names():
            data, q, a = self.printed(name)
            path = str(data)
            self.assertEqual(lint.check_context(self.entry(q, a), path, "2026-12-08"), [], name)
            cases = [
                ("a model answer shown as stated with no decision", "Q13",
                 lint.check_context(self.entry(q, a, answer_status="stated"), path, "2026-12-08")),
                ("a model answer shown as accepted-stated with no decision", "Q13",
                 lint.check_context(self.entry(q, a, answer_status="stated", state="accepted-stated"), path, "2026-12-08")),
                ("a state that is not the derived one", "Q08",
                 lint.check_context(self.entry(q, a, state="accepted-stated"), path, "2026-12-08")),
                ("another answer than the stored one", "Q27",
                 lint.check_context(self.entry(q, a, answer="Something nobody wrote."), path, "2026-12-08")),
                ("by_model hidden", "Q44", lint.check_context(self.entry(q, a, by_model=False), path, "2026-12-08")),
                ("a question another library asked", "Q27",
                 lint.check_context({**self.entry(q, a), "library": "clear"}, path, "2026-12-08")),
                ("a shown state that is not derived", "Q08",
                 lint.check_answer(self.envelope({"items": [{"id": "ASQ-0901", "state": "accepted-stated"}]},
                                                 [lint.STATED_NOTE, "expiry was not checked"]), path, "2026-12-08")),
                ("the reserved word accepted shown as a state", "Q10",
                 lint.check_answer(self.envelope({"items": [{"id": "ASQ-0901", "state": "accepted"}]}), path, "2026-12-08")),
                ("a stated decision shown without the word stated", "Q10",
                 lint.check_answer(self.envelope({"items": [{"id": "ASQ-0901", "state": "accepted-stated"}]}),
                                   str(self.printed(name, decided=True)[0]), "2026-12-08")),
                ("a traceback in an output", "Q19",
                 lint.check_answer(self.envelope({}, ["Traceback (most recent call last): x"]), path, "2026-12-08")),
                ("a trust word nothing can give", "Q12",
                 lint.check_answer(self.envelope({"id": "ASQ-0901", "trust_status": "reviewed"}), path, "2026-12-08")),
            ]
            self.assertGreaterEqual(len(cases), 8)
            for label, code, problems in cases:
                with self.subTest(scenario=name, brk=label):
                    self.assertTrue(any(p.startswith(code + " ") for p in problems), f"{code} not in {problems}")


if __name__ == "__main__":
    unittest.main()
