# ASQ: decisions

Date: 2026-12-07. These override the outline where they differ. The design (docs/design.md) is built on them.

- Package `asqlib`, command `asq`, token `asq`. Python standard library only. Apache-2.0. The library takes no action: it records and prints.
- Records, each written once and never edited: `asq-question/1` (ID `ASQ-NNNN`), `asq-assignment/1` (`ASG-NNNN`: who is asked to answer, by when),
  `asq-answer/1` (`ANS-NNNN`: text, who, date, evidence as hashes and locators only, confidence low/medium/high, bound to the question's hash),
  `asq-decision/1` (`DEC-NNNN`: a person accepts or rejects an ANSWER, bound to the answer's hash). IDs are highest existing number plus one.
- Kinds: `PIR`, `CCIR`, `FFIR`, `RFI`; an unknown kind is kept as `other` with a note, never refused. Priority `critical`, `high`, `normal`, `low`
  (default `normal`, stated). `due` is a date, the word `standing`, or null. `triage` (`collection` or `production`) is optional, from the earlier material.
- A question names what it blocks: `why` text plus `blocks`, a list of `<token>:<id>` references to a library item, plan or decision (unchecked text
  unless a catalogue snapshot is supplied: reuse EXACTLY the catalogue-snapshot rule of LEARN's design, section 4.6 for checking a reference).
- Nothing computed is stored. Lifecycle state is derived on every read: `open`, `assigned`, `answered`, `accepted-stated`, `rejected-stated`,
  `expired` (a `due` date before the `--as-of` date argument with no accepted-stated answer), `superseded` (another question names it in `replaces`).
  A typed name proves nothing: `accepted` and `rejected` wait for an authenticated record from the host, not built in these slices.
- Intake: `asq ask` (a person, arguments) and `asq collect FILE...` which reads `asq-ask/1` hand-off files (TOML or JSON: a list of question rows any
  library, agent or person can write). Reading questions straight out of another library's plan document is DEFERRED. Duplicates: the same
  (kind, folded text, sorted blocks) is not stored twice; the answer names the existing ID.
- Flow-back: `asq export --for TOKEN [--as-of D]` prints an `asq-context/1` document of that library's answered questions: accepted-stated answers
  marked as stated claims, unaccepted answers labelled `suggested`. ASQ never writes into the private overlay or any library: a person or the host
  places the file. A model may draft an answer: it is stored with `by_model: true`, always `suggested`, and never accepted without a person.
- The collection plan (which source answers which question) belongs to PLANS, not ASQ. Sub-questions and hierarchy are deferred.
- The private overlay already exists as one private repository for the family; ASQ reads only its `asq/` subfolder: routing (which role answers which
  kind), catalogue snapshots, added caution only. Real questions live in the owner's data folder (`--data DIR`); the repository ships invented ones.

## Ruling made while reviewing the design draft

- The state table is checked in this order: superseded, accepted-stated, expired, answered, rejected-stated, assigned, open. An
  overdue question with no accepted-stated answer is expired whatever else it holds.

## Rulings of the reconciliation

Made 2026-12-08 when the library, the independent checker, the example data and the design were set side by side. The design is
amended where these say so; docs/notes.md lists who was wrong in each (R1 to R22) and `tests/test_rulings.py` holds a test for each.

- A question's `content_hash` is the SHA-256 of the canonical JSON of the sixteen fields listed in design 1.1; it is the question's one
  hash, and `question_sha256` is that value. An answer's hash is over the twelve fields of design 1.3.
- An unknown `kind` is kept as `other` with a note, never refused: the checker treats a stored unknown kind as a note.
- `reason` of an accept is optional text or null; of a reject it is required.
- A person may accept a model's answer: the decision is `accepted-stated`, the answer keeps `by_model: true`, an export marks it `stated`
  and says a model drafted it.
- Each `blocks` entry is checked on its own: `block_checks` holds one row for each (`ref`, `checked`, `catalogue`, `item_sha256`,
  `reason`); `blocks_checked`, `catalogue` and `item_sha256` are no longer fields of a question.
- No snapshot on a read: one Q42 note for the folder.
- An export entry holds `state`, `answer_id` and `by_model` besides the ten fields; `generated` is the `--as-of` date or null.
- A stale assignment still assigns (design 5.1) and is noted; a stale answer counts for nothing.
- Duplicates are (kind, folded text, sorted blocks), whatever the text.
- A dry run names the ID it would take. Every answer that shows a state without `--as-of` says expiry was not checked; every answer that
  shows a `-stated` state says "stated"; `get` of an answer carries `answer_status`.
- Every write is checked by the independent checker before it is kept; it refuses what it would add a hard problem for. `asq check`
  runs it over a folder (exit 0 clean, 3 only notes, 1 a problem, 2 not readable).
