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
