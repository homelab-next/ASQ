"""Computed state and trust (decisions.md, design 5): derived on every read from the records present, never read from a file.

A hand-edited record cannot raise a state: only the stored records of the four kinds and the hashes decide it. `derive` has no
clock and no environment (the `as_of` date is an argument), and writes nothing.

The order of the state table is the one of docs/decisions.md: superseded, accepted-stated, expired, answered, rejected-stated,
assigned, open. An answer is fresh when its `question_sha256` is the question's current hash; a stale answer, and every
decision on it, counts for nothing and is reported. A decision is valid when its `answer_sha256` is the answer's hash; of the
valid decisions on an answer the later date wins, then the higher number.
"""

from .model import DECISION_WORDS, STANDING_DUE
from .text import record_id


class Derived:
    def __init__(self, store, as_of):
        self.store, self.as_of = store, as_of
        self.notes = []
        self.superseded = set()
        self.replaced_by = {}        # superseded question ID -> [the IDs that replace it]
        self.standing = {}           # decision ID -> its standing (model.STANDINGS)
        self.winner = {}             # answer ID -> the decision that counts
        self.answer_fresh = {}       # answer ID -> whether it is bound to the question's current hash
        self.assignment_fresh = {}
        self.state = {}              # question ID -> its state
        self._answers = {}           # question ID -> [fresh answer records]
        self._stale_answers = {}     # question ID -> [stale answer IDs]
        self._assignments = {}       # question ID -> [assignment records that name it]
        self._decisions = {}         # answer ID -> [decision IDs that name it]

    def fresh_answers(self, question_id):
        return list(self._answers.get(question_id, []))

    def stale_answers(self, question_id):
        return list(self._stale_answers.get(question_id, []))

    def assignments_of(self, question_id):
        return list(self._assignments.get(question_id, []))

    def decisions_of(self, answer_id):
        return list(self._decisions.get(answer_id, []))

    def stale_decisions(self, answer_id):
        return [d for d in self._decisions.get(answer_id, []) if self.standing[d] == "stale"]

    def accepted(self, question_id):
        """The fresh answer a person accepted (the later winning decision of them), or None."""
        best = None
        for answer in self._answers.get(question_id, []):
            won = self.winner.get(answer.id)
            if won is not None and won.fields["decision"] == "accept":
                key = (won.fields["date"], won.number)
                if best is None or key > best[0]:
                    best = (key, answer)
        return None if best is None else best[1]

    def answer_status(self, answer):
        """`stated` for an answer a person's accept counts for, `suggested` for every other (design 6)."""
        won = self.winner.get(answer.id)
        return "stated" if won is not None and won.fields["decision"] == "accept" else "suggested"

    def trust(self, record):
        """The trust word of a record (design 5.2): only what the records say. Nothing is above `drafted` here: `reviewed`
        and `tested` wait for an authenticated record from the host, which a file cannot be."""
        if record.kind == "question":
            return "drafted" if self._answers.get(record.id) else "skeleton"
        return "drafted"


def _expired(question, as_of):
    due = question.fields["due"]
    return as_of is not None and due is not None and due != STANDING_DUE and due < as_of


def derive(store, as_of=None):
    d = Derived(store, as_of)
    questions = store.records["question"]
    answers = store.records["answer"]
    for question in store.ordered("question"):
        replaced = question.fields["replaces"]
        if replaced is None:
            continue
        if replaced == question.id:
            d.notes.append(f"{question.id} names itself in replaces")
        elif replaced not in questions:
            d.notes.append(f"{question.id} replaces {replaced}, which is not stored")
        else:
            d.superseded.add(replaced)
            d.replaced_by.setdefault(replaced, []).append(question.id)
    for answer in store.ordered("answer"):
        question = questions.get(answer.fields["question"])
        if question is None:
            shown = answer.fields["question"] if record_id("ASQ").fullmatch(answer.fields["question"]) else "a question"
            d.notes.append(f"{answer.id} names {shown}, which is not stored")
            d.answer_fresh[answer.id] = False
            continue
        fresh = answer.fields["question_sha256"] == question.sha256
        d.answer_fresh[answer.id] = fresh
        (d._answers if fresh else d._stale_answers).setdefault(question.id, []).append(answer if fresh else answer.id)
    for assignment in store.ordered("assignment"):
        question = questions.get(assignment.fields["question"])
        if question is None:
            shown = assignment.fields["question"] if record_id("ASQ").fullmatch(assignment.fields["question"]) else "a question"
            d.notes.append(f"{assignment.id} names {shown}, which is not stored")
            d.assignment_fresh[assignment.id] = False
            continue
        d.assignment_fresh[assignment.id] = assignment.fields["question_sha256"] == question.sha256
        d._assignments.setdefault(question.id, []).append(assignment)
    valid = {}
    for decision in store.ordered("decision"):
        named = decision.fields["answer"]
        answer = answers.get(named)
        if answer is None:
            d.standing[decision.id] = "orphan"
            shown = named if record_id("ANS").fullmatch(named) else "an answer"
            d.notes.append(f"{decision.id} names {shown}, which is not stored")
            continue
        d._decisions.setdefault(named, []).append(decision.id)
        if decision.fields["question"] != answer.fields["question"]:
            d.standing[decision.id] = "orphan"
            d.notes.append(f"{decision.id} names {named} for another question than the answer is of")
        elif answer.fields["question"] in d.superseded:
            d.standing[decision.id] = "superseded"
        elif decision.fields["decision"] not in DECISION_WORDS:
            d.standing[decision.id] = "unrecognised"
        elif not d.answer_fresh[named] or decision.fields["answer_sha256"] != answer.sha256:
            d.standing[decision.id] = "stale"
        else:
            d.standing[decision.id] = "outweighed"
            valid.setdefault(named, []).append(decision)
    for named, decisions in valid.items():
        best = max(decisions, key=lambda x: (x.fields["date"], x.number))
        d.winner[named] = best
        d.standing[best.id] = "counts"
    for question in store.ordered("question"):
        fresh = d._answers.get(question.id, [])
        winners = [d.winner.get(a.id) for a in fresh]
        if question.id in d.superseded:
            state = "superseded"
        elif any(w is not None and w.fields["decision"] == "accept" for w in winners):
            state = "accepted-stated"
        elif _expired(question, as_of):
            state = "expired"
        elif any(w is None for w in winners):
            state = "answered"
        elif fresh:
            state = "rejected-stated"
        elif d._assignments.get(question.id):      # an assignment of another version still assigns (design 5.1); it is noted
            state = "assigned"
        else:
            state = "open"
        d.state[question.id] = state
    d.notes = sorted(d.notes, key=lambda note: (note.split()[0][:3], int(note.split()[0].rsplit("-", 1)[1])))
    return d
