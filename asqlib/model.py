"""The constants of the design: tokens, words, caps, the four record kinds and what each stores."""

TOKEN = "asq"
CONTRACT = 1

# the family tokens; a `blocks` reference or an `asked-by` that names another is kept as written, never refused
LIBRARIES = ("hunt", "clear", "harden", "assess", "strat2task", "path", "case", "learn", "asq", "loadout", "goals",
             "plans", "publish", "detect", "dissect")
KINDS_OF_QUESTION = ("PIR", "CCIR", "FFIR", "RFI")
OTHER = "other"
PRIORITIES = ("critical", "high", "normal", "low")
DEFAULT_PRIORITY = "normal"
TRIAGES = ("collection", "production")
CONFIDENCES = ("low", "medium", "high")
DEFAULT_CONFIDENCE = "medium"
DECISION_WORDS = ("accept", "reject")
STANDING_DUE = "standing"
GATES = ("none", "approve", "two-person")

# the computed states of a question, in the order the table of docs/decisions.md checks them
STATES = ("superseded", "accepted-stated", "expired", "answered", "rejected-stated", "assigned", "open")
# the standing of a decision, computed from the answer it names
STANDINGS = ("counts", "outweighed", "stale", "superseded", "orphan", "unrecognised")
ANSWER_STATUSES = ("stated", "suggested")
# no other word beside these, in any output
TRUST_WORDS = ("skeleton", "drafted", "reviewed", "tested")

TEXT_CAP = 1000      # a text field, a list entry
LIST_CAP = 100       # entries of a list shown or read from a record
BLOCKS_CAP = 20      # blocks of a question
EVIDENCE_CAP = 20    # evidence entries of an answer
ROWS_CAP = 200       # rows of one answer
NOTE_CAP = 20        # notes shown of one answer; the rest are counted
FILE_BYTES = 1 << 20     # the largest record or hand-off file read
SNAPSHOT_BYTES = 16 << 20   # the largest catalogue snapshot read
SNAPSHOT_IDS_CAP = 20_000   # the most item IDs read from one snapshot
FILES_CAP = 10_000   # the most files read from one folder
INTAKE_FILES_CAP = 100   # files per collect call
INTAKE_ROWS_CAP = 1000   # question rows per collect call
GAP_NOTES_CAP = 20       # gap notes per question

NOTES = {
    "stated": "stated: this decision is a claim written in a file, not an authenticated record",
    "stale": "stale: the decision was written against a different version of the answer",
    "stale_answer": "stale: the answer was written against a different version of the question",
    "model": "drafted by a model: an answer in this document was drafted by a model, whatever its status (by_model says which)",
    "stale_assignment": "stale: the assignment was written against a different version of the question",
}

# kind -> (folder, schema, ID prefix)
KINDS = {
    "question": ("questions", "asq-question/1", "ASQ"),
    "assignment": ("assignments", "asq-assignment/1", "ASG"),
    "answer": ("answers", "asq-answer/1", "ANS"),
    "decision": ("decisions", "asq-decision/1", "DEC"),
}
KIND_ORDER = ("question", "assignment", "answer", "decision")
ASK_SCHEMA = "asq-ask/1"
CONTEXT_SCHEMA = "asq-context/1"
ASK_KEYS = ("schema", "questions")
ROW_KEYS = ("kind", "text", "asked-by", "why", "priority", "due", "answerable-by", "blocks", "triage", "replaces")

# the fixed wordings of the notes a question holds: the screen never withholds these (they are ours, not input)
GAP = {
    "kind_missing": "kind not stated, kept as other",
    "kind_unknown": "kind not in the known list, kept as other",
    "asked_by": "asked-by not stated",
    "why": "why not stated: the question names no blocker",
    "text": "question text not stated",
    "priority_unknown": "priority not in the known list, read as normal",
    "due_bad": "due is not a date or the word standing, read as none",
    "triage_bad": "triage is not collection or production, read as none",
    "evidence": "evidence not stated",
    "replaces_bad": "replaces does not name a stored question, read as none",
    "replaces_taken": "replaces names a question another question already replaces, read as none",
}
# one wording each, for a field of the closed lists above; {f} is the field's name
GAP_FIELD = {
    "not_text": "wrong type: {f} is not a text, read as missing",
    "not_list": "wrong type: {f} is not a list, read as empty",
    "invisible": "{f}: invisible or control characters were removed",
    "cut_text": "cut: {f} is longer than 1000 characters",
    "bad_entries": "{f}: entries that are not texts were left out",
}
DEFAULT_ROWS = {"priority": "priority: normal (default)", "text_from_why": "text: taken from why (default)", "confidence": "confidence: medium (default)",
                "confidence_model": "confidence: low (default for a model's answer)"}
BLOCK_GAP = {
    "none": "names no item of the {t} catalogue",
    "many": "names {n} items of the {t} catalogue: a person must choose",
}
BLOCK_DEFAULT = {
    "no_snapshot": "blocks: not checked (no catalogue for {t})",
    "no_reference": "blocks: not checked (an entry is not of the form <token>:<id>)",
}
BLOCK_REASON = {
    "no_snapshot": "no catalogue for {t}",
    "no_reference": "an entry is not of the form <token>:<id>",
}
