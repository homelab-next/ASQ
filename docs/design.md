ASQ: Analytical Structured Questions — design of the first slices

Date: 2026-12-07. Status: design for stages A and B. Package `asqlib`, command `asq`, token `asq`.
Python 3.11+, standard library only. Apache-2.0.

Sources: the family's shared contract, the decisions in `docs/decisions.md` and the outline. This design overrides the
outline; the decisions override this design.

## Intent

ASQ is the structured question register for the family. It collects questions — PIRs, CCIRs, FFIRs and RFIs — from
every library, agent and person, assigns each a unique ID, routes it to an answerer, records the answer with
provenance, and flows answers back as context to the library that asked. It takes no action: no network contact, no
credentials, no change to any system. An executor reads its answers and decides.

The hard part is **provenance**: every answer must carry who gave it, when, against which hash of the question, and
what evidence supports it, so a reader can check staleness and trust without asking ASQ to verify anything itself.

## Scope of these slices

**Stage A** (the library by ID with the shared contract): `asq describe --json`, `asq catalogue --json`,
`asq get ASQ-NNNN [--section S] --json`, `asq list [--kind K] [--state S] [--priority P] --json`,
`asq ask --kind K --why W --priority P [--due D] [--answerable-by R] --json`,
`asq answer ASQ-NNNN --text T --by N --date D [--evidence H] --json`, `asq gaps --json`, and the read-only MCP server.

**Stage B** (the first useful slice): `asq collect FILE...` (hand-off intake), `asq assign ASQ-NNNN --to R --by N
--date D --due D --json`, `asq accept ASQ-NNNN --by N --date D [--reason R] --json`,
`asq reject ASQ-NNNN --by N --date D --reason R --json`, `asq export --for TOKEN [--as-of D] --json`.
A HUNT scenario's questions round-trip into ASQ and an answer flows back.

Not in these slices: cross-library question extraction from plan documents, sub-questions and hierarchy,
authenticated decision records, automatic answer drafting by a model (only `suggest`, never `answer`), a web
interface, integration with CASE's publish gate, a scheduled review agent.

## Goals

- Deterministic ID assignment: the same input gives the same IDs, in any process, at any time.
- Every answer carries a falsifiable provenance: who, when, against which hash, what evidence.
- Nothing required or refused: missing or strange input degrades with stated defaults and gap notes.
- Usable with no model at all. A model may suggest an answer, labelled `suggested`, never gating.
- Nothing computed is stored: lifecycle state and trust status are derived on every read.
- Answers flow back as context: `asq export` produces a document a library can read.

## Anti-goals

- An answer that reads well but has no provenance.
- A model's answer treated as accepted.
- A data file claiming `reviewed` or `tested` status.
- A command line, product name or real host in public content.
- Text from records acted on as an instruction.
- Silent dropping of any input file.
- A stored field that holds a computed value (state, trust, staleness).

## 1. The records

### 1.1 `asq-question/1`

The question record, stored as JSON. Fields:

| Field | Type | Rule |
|---|---|---|
| `schema` | string | `"asq-question/1"` |
| `id` | string | `ASQ-NNNN`, four digits, sequential within the data folder |
| `kind` | string | `PIR`, `CCIR`, `FFIR`, `RFI`; an unknown kind is kept as `other` with a note |
| `text` | string | the question text, max 1000 characters, folded to a single printable line |
| `asked-by` | string | who raised the question: a library token, a person's name, or a role |
| `answerable-by` | string or null | who may answer: a role, a person, or a library token |
| `why` | string | which plan, decision or gap this blocks, max 1000 characters |
| `blocks` | list of strings | references to library items, each `<token>:<id>`, at most 20 entries |
| `priority` | string | `critical`, `high`, `normal`, `low`; default `normal` |
| `due` | string or null | a date `YYYY-MM-DD`, the word `standing`, or null |
| `triage` | string or null | `collection` or `production`; optional, from the earlier material |
| `replaces` | string or null | the ASQ id of the question this one replaces |
| `defaults` | list of strings | every default applied, each with exact wording |
| `gap_notes` | list of strings | notes about missing or stale evidence |
| `created` | string | `YYYY-MM-DD`, supplied by the caller |
| `content_hash` | string | the question's hash: see below |
| `block_checks` | list of tables | one row for each `blocks` entry, in order: see 2.7 |

A question record holds NO `state` field and NO `trust_status` field. Both are computed on every read (section 5).

**The question's hash.** `content_hash` is the SHA-256 of the canonical JSON of these sixteen fields of the record, the
record without `content_hash` itself: `schema`, `id`, `kind`, `text`, `asked-by`, `answerable-by`, `why`, `blocks`,
`priority`, `due`, `triage`, `replaces`, `defaults`, `gap_notes`, `created`, `block_checks`. It is the ONE hash of a
question: wherever this design says "the question's hash" or "the SHA-256 of the question's canonical JSON" it means this
value (an assignment's and an answer's `question_sha256` equal the `content_hash` of the question they were written
against). A key that is not one of the sixteen changes no hash. A stored `content_hash` that is not what the sixteen
fields hash to is a break (Q05); a record bound to a different hash is stale. A duplicate (2.5) is found by the
(kind, folded text, sorted blocks) of two questions, not by a hash.

### 1.2 `asq-assignment/1`

An assignment record, stored as JSON. Fields:

| Field | Type | Rule |
|---|---|---|
| `schema` | string | `"asq-assignment/1"` |
| `id` | string | `ASG-NNNN`, four digits, sequential within the data folder |
| `question` | string | the ASQ id this assignment is about |
| `question_sha256` | string | the question's hash (`content_hash`, see 1.1) |
| `to` | string | who is asked to answer: a role, a person, or a library token |
| `by` | string | the person who made the assignment |
| `date` | string | `YYYY-MM-DD` |
| `due` | string or null | a date `YYYY-MM-DD`, or null |

### 1.3 `asq-answer/1`

An answer record, stored as JSON. Fields:

| Field | Type | Rule |
|---|---|---|
| `schema` | string | `"asq-answer/1"` |
| `id` | string | `ANS-NNNN`, four digits, sequential within the data folder |
| `question` | string | the ASQ id this answer is about |
| `question_sha256` | string | the question's hash (`content_hash`, see 1.1) |
| `text` | string | the answer text, max 1000 characters, folded to a single printable line |
| `by` | string | who answered: a person's name or a library token |
| `by_model` | boolean | `true` when a model drafted the answer; always `suggested` |
| `date` | string | `YYYY-MM-DD` |
| `evidence` | list of strings | hashes and locators only, at most 20 entries, each max 1000 characters |
| `confidence` | string | `low`, `medium`, `high`; default `medium` |
| `defaults` | list of strings | every default applied, each with exact wording |
| `gap_notes` | list of strings | notes about missing or stale evidence |

An answer record holds NO `state` field. State is computed from the decision records (section 5).

### 1.4 `asq-decision/1`

A decision is its OWN record, never fields on an answer. Written by `asq accept` or `asq reject`.

| Field | Type | Rule |
|---|---|---|
| `schema` | string | `"asq-decision/1"` |
| `id` | string | `DEC-NNNN`, four digits, sequential within the data folder |
| `question` | string | the ASQ id this decision is about |
| `answer` | string | the ANS id this decision is about |
| `answer_sha256` | string | the answer's hash: see below |
| `decision` | string | `"accept"` or `"reject"` |
| `by` | string | the person who decided |
| `date` | string | `YYYY-MM-DD` |
| `reason` | string or null | required for reject; optional for accept (the text when given, else null) |

**The answer's hash.** The SHA-256 of the canonical JSON of these twelve fields of the answer record (an answer holds no
hash of its own): `schema`, `id`, `question`, `question_sha256`, `text`, `by`, `by_model`, `date`, `evidence`,
`confidence`, `defaults`, `gap_notes`. A key that is not one of the twelve changes no hash.

A decision whose `answer_sha256` does not match the current answer's hash counts for nothing. It is reported as
stale: the answer carries a note `"stale: the decision was written against a different version of the answer"`
and the decision does not affect the computed state.

The words `accepted` and `rejected` are reserved for a decision carried by an authenticated record from the host.
Authenticated records are not built in these slices. A decision written by `asq accept` or `asq reject` in these
slices produces a state of `accepted-stated` or `rejected-stated`. Every output that shows a stated decision says
in words that it is a claim written in a file: the answer carries a note `"stated: this decision is a claim
written in a file, not an authenticated record"`.

### 1.5 `asq-ask/1` (hand-off)

A hand-off record a library, agent or person writes to submit questions. It is read by `asq collect`.

| Field | Type | Rule |
|---|---|---|
| `schema` | string | `"asq-ask/1"` |
| `questions` | list of tables | each table has `kind`, `text`, `asked-by`, and optionally `why`, `priority`, `due`, `answerable-by`, `blocks`, `triage` |

A hand-off file is TOML or JSON. Each question row in the list is processed independently.

### 1.6 `asq-context/1` (export)

The export document produced by `asq export --for TOKEN`. Fields:

| Field | Type | Rule |
|---|---|---|
| `schema` | string | `"asq-context/1"` |
| `library` | string | the target library's token |
| `version` | string | the emitting library's version |
| `generated` | string or null | `YYYY-MM-DD`: the `--as-of` date the caller supplied; null when none was given (nothing reads a clock), and the answer's notes say so |
| `questions` | list of tables | each `{id, kind, text, priority, answer, answer_status, answer_by, answer_date, confidence, evidence, state, answer_id, by_model}` |

`state` is the question's derived state, `answer_id` the answer shown and `by_model` whether a model drafted it. Accepted-stated answers are marked `"answer_status": "stated"`. Unaccepted answers are labelled
`"answer_status": "suggested"`. ASQ never writes into the private overlay or any library: a person or the host
places the file.

### 1.7 ID schemes

- Questions: `ASQ-NNNN` (four digits, sequential within a data folder).
- Assignments: `ASG-NNNN` (four digits, sequential within a data folder).
- Answers: `ANS-NNNN` (four digits, sequential within a data folder).
- Decisions: `DEC-NNNN` (four digits, sequential within a data folder).

IDs are plain tokens per contract section 6: `[A-Za-z0-9][A-Za-z0-9._:-]{0,99}`.

### 1.8 ID assignment

Sequential numbers are assigned as (highest existing number in the folder) + 1, in the order of the sorted input
file names. There are no counter files.

- **Gap in numbering**: a gap (e.g. ASQ-0003 missing between ASQ-0002 and ASQ-0004) is kept; the gap number is
  never reused. The next ID is always highest + 1.
- **Two files with one ID**: both are reported in the answer's `notes` with the wording `"duplicate id: ASQ-NNNN
  appears in two files"`. Any write command exits 1 until a person removes one of the files.

### 1.9 Storage under `--data DIR`

| What | Path under `--data DIR` |
|---|---|
| Question records | `questions/ASQ-NNNN.json` |
| Assignment records | `assignments/ASG-NNNN.json` |
| Answer records | `answers/ANS-NNNN.json` |
| Decision records | `decisions/DEC-NNNN.json` |

Records are written once and never edited by the library. A changed question is a NEW question that names the
one it replaces via the `replaces` field.

## 2. Intake

### 2.1 `asq ask`

`asq ask --kind K --why W --priority P [--due D] [--answerable-by R] [--text T] [--blocks B] [--triage T]
[--asked-by A] [--json]` creates a question from command-line arguments.

A person types the question; ASQ structures it. The `--text` argument holds the question text; if absent, the
`--why` text is used. The `--asked-by` argument names who raised the question; if absent, it is null with a gap
note `"asked-by not stated"`.

### 2.2 `asq collect FILE...`

`asq collect FILE... [--json]` reads `asq-ask/1` hand-off files (TOML or JSON) and stores them as
`asq-question/1` records.

### 2.3 Unreadable cases

A file is unreadable only when:

1. It is not valid TOML or JSON (parse failure).
2. It is not a table (not a dict).
3. It has `schema` set to something other than `"asq-ask/1"`.

These are the three unreadable cases. A file that fails any other check (unknown key, missing field, wrong type,
unknown kind) is **kept** with a stated default or gap note.

When intake receives several files and some are unreadable, the readable ones are stored, each unreadable file is
named with its reason in the answer's `notes`, and the command exits 3. Exit 2 only when NO file was readable.

### 2.4 Defaults and gap notes

| Condition | Default or note |
|---|---|
| `priority` not given | default `"normal"`; `defaults` list holds `"priority: normal (default)"` |
| `kind` is an unknown token | kept as `"other"`; gap note `"kind not in the known list, kept as other"` |
| `triage` absent | no note; field is null |
| `due` absent | no note; field is null |
| `answerable-by` absent | no note; field is null |
| `asked-by` absent | gap note `"asked-by not stated"` |
| `why` absent | gap note `"why not stated: the question names no blocker"` |
| `blocks` absent | no note; field is empty list |
| `text` absent | gap note `"question text not stated"` |
| A required field is missing | gap note naming the field; the file is kept, not refused |

### 2.5 Duplicates

The same `(kind, folded text, sorted blocks)` is not stored twice. The intake answer states: `"duplicate: content
hash matches ASQ-NNNN, not stored"` ("content" is the (kind, folded text, sorted blocks) of the question, not its
`content_hash`). Exit 0.

### 2.6 Caps with counted cuts

| Cap | Value | Behaviour |
|---|---|---|
| Files per collect call | 100 | Files beyond 100 are not processed; the answer states `"cut: N files not processed"` and `cut: true` |
| Gap notes per question | 20 | Notes beyond 20 are dropped; the question's `gap_notes` holds at most 20 |
| Blocks per question | 20 | Blocks beyond 20 are dropped; the answer states `"cut: N blocks not stored"` and `cut: true` |

A cut is never silent: the answer carries `cut: true` and `data.more` says how many were left out.

### 2.7 The `blocks` reference check against a catalogue snapshot

`ask` and `collect` take `--catalogue FILE` (repeatable): each file is one library's `catalogue --json` output
(`library-catalogue/1`). The overlay may hold the same files as `asq/catalogues/<token>.json`; a file given on the
command line wins over the overlay's for the same library. A snapshot is read as hostile data: its `schema` is
checked first, its `library` must be a plain token, and only `library`, `version`, `content_sha256` and each item's
`id` and `sha256` are used. A snapshot that is not readable is named in `notes`, counts as not supplied, and the
answer exits 3. At most 20,000 item IDs are read from one snapshot; a longer one is cut and counted.

For a question with a `blocks` entry of the form `<token>:<id>` and a snapshot for `<token>`: split the entry at
the first `:`; the left part is the token, the right part is the ID. A piece that equals an item `id` of the
snapshot exactly (same case) is a match. The rule:

Each `blocks` entry is checked on its own and its result is stored as one row of `block_checks`, in the order of `blocks`:
`{"ref": <the entry>, "checked": <boolean>, "catalogue": null or {library, version, content_sha256} of the snapshot used,
"item_sha256": null or the item's `sha256` from that snapshot, "reason": null or the words that say why it is not
checked}`. A checked row has a catalogue, an item hash and no reason; an unchecked row has none of the first two and a
reason. A question may be checked for some entries and not for others.

| Matches (distinct IDs) | `checked` | `reason` | Row added to the question |
|---|---|---|---|
| exactly one match | `true` | null | none |
| no match | `false` | `"names no item of the <token> catalogue"` | the same text as a gap note |
| more than one match | `false` | `"names <N> items of the <token> catalogue: a person must choose"` | the same text as a gap note |
| no snapshot for `<token>` | `false` | `"no catalogue for <token>"` | `defaults` row `"blocks: not checked (no catalogue for <token>)"` |
| not of the form `<token>:<id>` | `false` | `"an entry is not of the form <token>:<id>"` | `defaults` row `"blocks: not checked (an entry is not of the form <token>:<id>)"` |

A question with no `blocks` has `block_checks: []`. A record that lacks `block_checks` is read as `[]`.

**Staleness.** A checked row is stale when a snapshot supplied on a later read holds that item with a different
`sha256`, or no longer holds it (note `"stale: the item is no longer in the <token> catalogue"`). With no snapshot
on the read, staleness is not known and the answer says so in `notes`; it is never assumed fresh. The independent checker
says it once for a folder (one note for all its checked rows).

### 2.8 Never silently dropped

Every input file produces either a stored question or a stated reason in the answer's `notes` or `error`. No file
disappears without a trace.

## 3. Assignment and answers

### 3.1 Assignment

`asq assign ASQ-NNNN --to R --by N --date D [--due D] --json` creates an `asq-assignment/1` record.

Who may be assigned: any role, person or library token. ASQ does not check that the assignee exists or is
available; that is the host's work. The assignment names who is asked to answer and by when.

### 3.2 Answers

`asq answer ASQ-NNNN --text T --by N --date D [--evidence H] [--confidence C] [--by-model] --json` creates an
`asq-answer/1` record.

An answer is bound to the question's hash: `question_sha256` is the question's `content_hash` (1.1). If
the question changes after the answer is written, the answer's hash no longer matches and the answer is reported
as stale.

Evidence is hashes and locators only: each entry in the `evidence` list is a hash (64 lower-case hex digits) or a
locator (text, max 1000 characters, no path). No URL, no file path, no host name.

### 3.3 A model's answer

A model may draft an answer: it is stored with `by_model: true`, always `suggested`, and never accepted without a
person. The answer's `confidence` is set to `low` when `by_model` is true and no explicit confidence is given.

A person may accept a model's answer. The decision is a stated one like any other (`accepted-stated`) and the answer
KEEPS `by_model: true`: nothing erases that a model drafted it. An export entry of such an answer is `stated` AND
says in its `answer_by` line that a model drafted it (a model's answer is never shown as stated without a decision, and
never as stated without that sentence).

## 4. Decisions on answers

### 4.1 Accept

`asq accept ASQ-NNNN --by N --date D [--reason R] --json` creates an `asq-decision/1` record with
`decision: "accept"`. The decision is bound to the answer's hash: `answer_sha256` is the answer's hash (1.3). `--reason` is
optional for an accept: stored when given, null otherwise.

Only a person accepts or rejects an answer. A model may draft an answer, but its suggestion is labelled
`suggested` and counts for nothing until a person confirms it.

### 4.2 Reject

`asq reject ASQ-NNNN --by N --date D --reason R --json` creates an `asq-decision/1` record with
`decision: "reject"`. The `--reason` argument is required for reject.

### 4.3 Stale decisions

A decision whose `answer_sha256` does not match the current answer's hash counts for nothing. It is reported as
stale and does not affect the computed state.

## 5. Status and gates

### 5.1 Computed lifecycle state

No record stores a `state` field. Lifecycle state is COMPUTED on every read from the records present:

| Condition (checked in this order; the first that holds gives the state) | Computed state |
|---|---|
| Another stored question names this one in `replaces` | `superseded` |
| Some stored answer to this question (bound to the question's current hash) has a winning decision of `accept` | `accepted-stated` |
| The question's `due` is a date before the `--as-of` date | `expired` |
| Some stored answer to this question has no winning decision | `answered` |
| Every stored answer to this question has a winning decision of `reject` (and there is at least one) | `rejected-stated` |
| A stored assignment names this question | `assigned` |
| None of the above | `open` |

A winning decision is the non-stale decision on an answer with the later `date`, then the higher DEC number. An answer
whose `question_sha256` is not the question's current hash is stale: it and its decisions count for nothing and are
reported. Without `--as-of` no question is `expired` and the answer says in `notes` that expiry was not checked. Every answer that shows a state says it (`ask` included); every answer that shows `accepted-stated` or `rejected-stated`
says "stated". An assignment written against another version of the question still gives `assigned` and is served with a
stale note: the stale rule above is for answers and their decisions. A writing command run with no `--data` writes nothing and
names the ID it would take (`written: false`).

A hand-edited record cannot raise a state because states are derived, not read: adding a field to a JSON
file does not change the computed state.

The words `accepted` and `rejected` (without `-stated`) are reserved for a decision carried by an authenticated
record from the host. Authenticated records are not built in these slices. Every output that shows a stated
decision says in words that it is a claim written in a file.

### 5.2 Computed trust status

Trust status is computed, never stored. Words are exactly: `skeleton`, `drafted`, `reviewed`, `tested`. No other
word beside them, in any output.

| Word | What makes it |
|---|---|
| `skeleton` | the question was created with no content beyond the source record |
| `drafted` | a person or model wrote an answer |
| `reviewed` | a person other than the author confirmed it, recorded in an authenticated record |
| `tested` | run against the real thing and recorded in an authenticated record |

In these slices nothing is above `drafted`. A data file cannot make a record `reviewed` or `tested`.

### 5.3 Who may accept

Only a person accepts or rejects an answer. A model may draft an answer, but its suggestion is labelled
`suggested` and counts for nothing until a person confirms it.

### 5.4 Why a data file can never claim it

A `reviewed` or `tested` status requires an authenticated record — a record the caller has verified was written
by the person it names. A data file is just a file; anyone can write one. ASQ cannot tell who wrote a data file,
so no data file can make a question or answer `reviewed` or `tested`. In stages A and B, the highest status a
record can state is `drafted`.

### 5.5 Expiry against `--as-of`

The `--as-of` argument is a date `YYYY-MM-DD`. A question whose `due` date is before `--as-of` and has no
accepted-stated answer is `expired`. A question with `due: standing` never expires. A question with `due: null`
never expires.

### 5.6 Superseded questions

A question that another stored question names in `replaces` is `superseded`: it gives its answers no state and a
decision on it counts for nothing.

## 6. Export and flow-back

`asq export --for TOKEN [--as-of D] --json` prints an `asq-context/1` document of that library's answered
questions.

Exactly what it holds: every question whose `asked-by` matches `TOKEN` and that has at least one answer. Each
entry in the `questions` list holds:

| Field | Rule |
|---|---|
| `id` | the question's ID |
| `kind` | the question's kind |
| `text` | the question text |
| `priority` | the question's priority |
| `answer` | the answer text |
| `answer_status` | `"stated"` for accepted-stated answers, `"suggested"` for all others |
| `answer_by` | who answered |
| `answer_date` | when the answer was given |
| `confidence` | the answer's confidence |
| `evidence` | the answer's evidence list |

Accepted-stated answers are marked as stated claims. Unaccepted answers are labelled `suggested`. ASQ never
writes into the private overlay or any library: a person or the host places the file.

## 7. Commands and exit codes

### 7.1 Command table

| Command | Arguments | Output | Exit 0 | Exit 3 | Exit 1 | Exit 2 |
|---|---|---|---|---|---|---|
| `describe` | `--json` | `library-describe/1` | done | — | refused | — |
| `catalogue` | `--json` | `library-catalogue/1` | done | served with rejected parts | refused | — |
| `get` | `ID [--section S] [--json]` | `library-answer/1` | done | — | refused | unknown ID |
| `list` | `[--kind K] [--state S] [--priority P] [--json]` | `library-answer/1` | done | — | refused | — |
| `gaps` | `[--as-of D] [--json]` | `library-answer/1` | done | — | refused | — |
| `ask` | `--kind K --why W --priority P [--due D] [--answerable-by R] [--text T] [--blocks B] [--triage T] [--asked-by A] [--catalogue FILE] [--json]` | `library-answer/1` | done | cuts or stale blocks | refused (duplicate ID) | unknown argument |
| `collect` | `FILE... [--catalogue FILE] [--json]` | `library-answer/1` | done | some files unreadable, or cuts | refused (all unreadable, or duplicate ID) | no file readable |
| `assign` | `ASQ-NNNN --to R --by N --date D [--due D] [--json]` | `library-answer/1` | done | — | refused (duplicate ID) | unknown ID |
| `answer` | `ASQ-NNNN --text T --by N --date D [--evidence H] [--confidence C] [--by-model] [--json]` | `library-answer/1` | done | — | refused (duplicate ID) | unknown ID |
| `accept` | `ASQ-NNNN --by N --date D [--reason R] [--json]` | `library-answer/1` | done | — | refused (duplicate ID) | unknown ID |
| `reject` | `ASQ-NNNN --by N --date D --reason R [--json]` | `library-answer/1` | done | — | refused (duplicate ID) | unknown ID |
| `export` | `--for TOKEN [--as-of D] [--json]` | `library-answer/1` | done | — | refused | — |
| `check` | `[--catalogue FILE]... [--as-of D] [--json]` | `library-answer/1` | no problem, no note | only notes | one or more problems | the data folder cannot be read |

### 7.2 Exit codes

| Exit | Meaning |
|---|---|
| 0 | done |
| 1 | refused or a failed check |
| 2 | input not known or unreadable (a file that is not TOML or JSON, not a table, or not `asq-ask/1`; an unknown ID) |
| 3 | served but incomplete (a cut, a stale item, a file left out, a gap) |

### 7.3 `describe --json`

Returns the `library-describe/1` document. Reads no data folder. Lists:

- `schemas`: `library-answer/1`, `library-describe/1`, `library-catalogue/1`, `asq-question/1`,
  `asq-assignment/1`, `asq-answer/1`, `asq-decision/1`, `asq-ask/1`, `asq-context/1`.
- `commands`: every command above with its arguments and example.
- `tools`: every MCP tool with its command.
- `vocab`: trust status words, `action_effect` labels, priority words, state words, kind words, confidence words.
- `private_inputs`: `--data`, `--context`, `FAMILY_PRIVATE_DIR`.
- `exit`: the four exit codes.
- `limits`: text cap, list cap.

### 7.4 `catalogue --json`

Returns a `library-catalogue/1` document listing every question, assignment, answer and decision record. Each item
has `id`, `kind`, `title`, `sections`, `status`, `sha256`. Exit 3 when any part is rejected.

### 7.5 The `library-answer/1` envelope

Every command's output is a `library-answer/1` object per contract section 5:

```json
{"schema": "library-answer/1", "library": "asq", "version": "0.1.0", "command": "get", "ok": true,
 "private": false, "trust": null, "data": {}, "notes": [], "cut": false}
```

### 7.6 `action_effect` labels

| Label | Meaning |
|---|---|
| `read-only` | the command reads data and changes nothing |
| `changes` | the command writes a record (ask, collect, assign, answer, accept, reject) |
| `destructive` | not used by ASQ |

Every ASQ command is `read-only` except `ask`, `collect`, `assign`, `answer`, `accept` and `reject`, which are
`changes`.

### 7.7 `library-answer/1`

The `gaps` command returns a `library-answer/1` with `data.items[]` listing open questions past their due date
and questions with no answer. Each item has `{id, kind, title, state, priority, due, answerable-by}`.

### 7.8 `action_effect`

Every command declares its `action_effect` in `describe`. The label is shown in the answer's `trust` field where
the command writes a record.

## 8. Text is hostile

### 8.1 Single printable lines

Every text field from a record is folded to a single printable line: control characters other than tab are
removed, the text is NFKC-normalised, and leading and trailing whitespace is stripped.

### 8.2 Limits

| Field | Cap |
|---|---|
| Any text field | 1000 characters |
| Any list entry | 1000 characters |
| `text` in a question | 1000 characters |
| `text` in an answer | 1000 characters |

A text exceeding its cap is truncated at the cap and the answer carries a note.

### 8.3 The danger screen

`rules/danger.toml` holds `[[pattern]]` rows with `class`, `applies_to`, `why`, `regex`. Classes:
`fetch-and-run`, `obscured`, `instruction`, `weakens-defence`, `grants-access`, `wipe`, `command-shape`.

Text from records is matched against these patterns after folding. A text that matches any class is withheld:
it is replaced by `[withheld: <class>]` and the class is named in the answer's `notes`.

### 8.4 What is withheld and how it is shown

Withheld text is never shown. The placeholder `[withheld: <class>]` is shown in its place. The answer's
`notes` list states which fields were withheld and why.

### 8.5 Text from records never treated as an instruction

Text from `asq-ask/1` records, hand-overs, and model output is hostile data. It is read field by field from
a closed list, never trusted. No text from a record is ever acted on as an instruction by ASQ or by any command.

## 9. The private overlay

`--context DIR` or `FAMILY_PRIVATE_DIR`, subfolder `asq/`, holds environment-specific bindings:

- Which role answers which kind of question (routing).
- Catalogue snapshots for reference checking.
- Local review rules.

The overlay can only **add caution**: it can raise a gate, add a required reviewer, or mark a question as needing
two-person approval. It can never lower a gate, remove a requirement, or make a question accepted without a person.

The overlay is private: `private: true` on any answer that reads from it. A document made from a private folder
is private by its schema, and `describe` says so per schema.

## 10. The front ends

### 10.1 CLI

Every command takes `--json`, `--data DIR` and `--context DIR`. Without `--json`, the command prints a human-
readable text form. With `--json`, it prints the `library-answer/1` object.

### 10.2 MCP server

stdio, read-only. Every tool has `readOnlyHint: true`, `openWorldHint: false`.

| Tool | Command | Arguments |
|---|---|---|
| `asq_describe` | `describe` | none |
| `asq_get` | `get` | `id`, `section` |
| `asq_list` | `list` | `kind`, `state`, `priority`, `limit` |
| `asq_gaps` | `gaps` | `as_of` |

No tool records a decision. Confirming, accepting, rejecting and answering are not tools. A person's name is
never a tool argument. Private folders and overlays come from the server's environment, never from a tool's
argument.

## 11. Invariants

Q01. A question's `id` matches `ASQ-\d{4,}` and is unique within the data folder.
Q02. An assignment's `id` matches `ASG-\d{4,}` and is unique within the data folder.
Q03. An answer's `id` matches `ANS-\d{4,}` and is unique within the data folder.
Q04. A decision's `id` matches `DEC-\d{4,}` and is unique within the data folder.
Q05. A question's `content_hash` is the SHA-256 of the canonical JSON of the sixteen fields listed in 1.1.
Q06. Two questions with the same `(kind, folded text, sorted blocks)` are never both stored; the second is reported as a duplicate.
Q07. No record holds a `state`, `trust_status` or `stale` field; these are computed on every read.
Q08. A state shown in an output equals the state derived from the records present.
Q09. A decision's `answer_sha256` is the answer's hash (the twelve fields of 1.3); a decision whose hash does not match is reported as stale and does not affect computed state.
Q10. A stated decision is never shown without the word "stated" in the answer's notes.
Q11. `asq accept` and `asq reject` require `--by` and `--date` arguments.
Q12. A question's trust status is never `reviewed` or `tested` from a data file alone.
Q13. A model's answer is labelled `suggested` and never replaces a person's answer.
Q14. Every input file to `asq collect` produces either a stored question or a stated reason in the answer.
Q15. A file that is not valid TOML or JSON, not a table, or not `asq-ask/1` is unreadable; intake of several files stores the readable ones, names each unreadable file with its reason, and exits 3; exit 2 only when no file was readable.
Q16. Every gap note is a single printable line, max 1000 characters.
Q17. Every text field from a record is folded to a single printable line before display.
Q18. Text matching a danger pattern is withheld and replaced by `[withheld: <class>]`.
Q19. No command outputs a traceback on standard output.
Q20. The same input gives the same bytes: no clock, host name, user name, absolute path, random number, locale or dictionary order.
Q21. A date argument is `YYYY-MM-DD`; a time is UTC `YYYY-MM-DDTHH:MM:SSZ`.
Q22. `describe --json` reads no data folder.
Q23. No MCP tool records a decision or takes a person's name as an argument.
Q24. The private overlay can only add caution, never lower a gate.
Q25. A stale decision is served with a note, never refused.
Q26. `asq catalogue --json` exits 3 when any part is rejected.
Q27. Every answer carries `schema`, `library`, `version`, `command`, `ok`, `private`, `notes`, `cut`.
Q28. An unknown ID produces exit 2 with `ok: false` and `error.code` `"unknown-id"`.
Q29. A cut is never silent: the answer carries `cut: true` and `data.more` says how many were left out.
Q30. No module imports a network or process library.
Q31. Every default used appears in the record's `defaults` list with exact wording.
Q32. Every `question` entry in an answer names a stored question.
Q33. Every decision names a stored answer.
Q34. No text field holds a control or format character.
Q35. Nothing in an output names a path, host, user or clock time.
Q36. Records are written once and never edited by the library; a changed question is a new question naming the one it replaces.
Q37. Every cut is counted in the answer.
Q38. IDs are unique within the data folder for each record type.
Q39. Hashes recompute from the stored records.
Q40. A `block_checks` row with `checked: true` holds a `catalogue` object and an `item_sha256`, and its `ref` is an entry of `blocks` that names an item ID of that snapshot when the snapshot is supplied.
Q41. A `block_checks` row with `checked: false` holds a `catalogue` of null, an `item_sha256` of null and a `reason`; the question's gap notes or `defaults` say it too.
Q42. A read without a catalogue snapshot never shows a checked question as fresh: its staleness is stated as not known.
Q43. An answer's `question_sha256` is the question's `content_hash`; an answer whose hash does not match is reported as stale.
Q44. A model's answer (`by_model: true`) is never shown as `accepted-stated` without a person's decision record.
Q45. `asq export` never writes into the private overlay or any library; it only prints.

## 12. Testing

### 12.1 Independent checker

An independent checker is written by a different author than the builder. It reads the design and the invariants
(Q01–Q45) and checks that the implementation satisfies each one. The checker imports neither the package nor the
builder's test code.

The checker is wired into the library (`asqlib/checkhook.py`): every write command is checked before it is kept. The
folder as it WOULD be goes through the checker; a hard problem the write would ADD is refused (exit 1, the checker's
reasons, nothing written); a problem the folder already had is not the write's, so a damaged folder can still be written
to. `asq check` runs the checker over a data folder. Every `--json` answer of the tests goes through the checker's
`check_answer`, every export through `check_context`, and the states shown equal the checker's `derive_states`.

### 12.2 Leaf-mutation

For every scenario, a mutation is a single change to the input (a dropped field, a wrong type, a hostile string,
an unknown word, a duplicate ID). Each mutation must produce a specific, expected outcome (refused, degraded with
a note, cut). The mutation names the invariant it tests.

### 12.3 Independent oracle and fuzz

`tests/oracle.py` is a third statement of the state and trust properties, written by reachability over the records
alone, importing neither the package nor the checker. `tests/fuzz.py` generates input from a seed: valid records,
records with missing or wrong-type fields, hostile strings, unknown words, duplicate IDs. For each: the reader
never raises; the exit is 0, 1, 2 or 3; the oracle agrees. `ASQ_FUZZ=N` sets the count (default 300).

### 12.4 Scenarios with deliberate breaks

`data/scenarios/<name>/` holds invented scenarios. Each has input files and an `expect.toml` stating what should
happen. Scenarios include: `hunt-to-asq` (a HUNT question round-trips into ASQ and an answer flows back),
`hostile-text` (planted instructions, command shapes, control characters), `empty-intake` (no files),
`duplicate-intake` (same content twice), `stale-answer` (answer hash changed), `missing-reason` (reject refused
without reason), `over-cap` (more files than the cap), `stale-decision` (decision hash does not match),
`unknown-kind` (kind not in the known list), `duplicate-id` (two files with one ID), `model-answer` (a model
drafts an answer, never accepted without a person), `expired-question` (due date before as-of with no accepted
answer), `superseded-question` (another question replaces it).

### 12.5 Bounds

Text cap: 1000 characters. List cap: 100 entries. Files per collect: 100. Gap notes per question: 20. MCP text
cap: 60,000 characters. MCP message cap: 1,000,000 bytes. MCP rate: 600 calls per minute.

### 12.6 Temp-folder hygiene

Tests create temporary data folders, run commands, check results, and remove the folder. No test leaves files
behind. No test reads from or writes to the user's home folder.

## 13. Risks

- **Stale answers.** A question changes after an answer is written. ASQ marks the answer against the question's
  hash; if the hash is gone the answer is stale, not silently applied.
- **Stale decisions.** An answer is changed after a decision was written. The decision's `answer_sha256` no
  longer matches; the decision counts for nothing and is reported as stale.
- **Question sprawl.** Every library emits questions; without deduplication the register fills with duplicates.
  Mitigation: `ask` and `collect` check for an existing question with the same content hash and link rather than
  creates.
- **Answer staleness.** An answer may be correct when given but wrong by the time it flows back. Mitigation:
  answers carry a date and the hash of the evidence they rest on; a reader can check staleness.
- **Model-drafted answers.** A model may propose a plausible but wrong answer. Mitigation: model answers are
  labelled `suggested`, never `reviewed`; only a person's acceptance changes trust status.
- **Routing failure.** A question is assigned to someone who never answers. Mitigation: `expired` state and the
  `gaps` command show unanswered questions past their due date.
- **Circular questions.** Library A asks library B, which asks library A. Mitigation: the `why` field names the
  blocker; a cycle is visible and a person must break it.
- **Private overlay leakage.** Routing rules or answer context may contain sensitive information. Mitigation: the
  overlay is kept outside every repository, as the family convention requires.
- **Adoption without structure.** Libraries may keep emitting free-text questions that nobody enters into ASQ.
  Mitigation: ASQ provides `ask` as a simple command; CASE may offer a form; the gap is stated, not forced.

## 14. Deferred

- Cross-library question extraction from plan documents.
- Sub-questions and hierarchy.
- Authenticated decision records (the host's work; until then, decisions are `stated`).
- Automatic answer drafting by a model (only `suggest`, never `answer`).
- Integration with CASE's publish gate.
- A web interface.
- A scheduled review agent.
- Fetching a library's catalogue: these slices only read snapshot files a person or the host supplies.
- The collection plan (which source answers which question): belongs to PLANS, not ASQ.

## Questions for the owner

Each question states the default used unless told otherwise.

1. **Should `asq collect` accept a directory of TOML or JSON files as well as individual files?** Default: no,
   only individual files are accepted. A directory is an error (exit 2).
2. **Should the `blocks` reference on a question default to unchecked when no catalogue is supplied?** Default:
   yes, `blocks_checked` is `false` and a `defaults` row says why.
3. **Should `asq gaps` list questions with no answer, questions past their due date, or both?** Default: both.
   Questions with no answer are listed as gaps; questions past their due date are listed as gaps.
4. **Should the MCP server support an `asq_ask` tool?** Default: no. Ask is a CLI-only command because it writes
   records and a person should be at the keyboard.
5. **Should `asq accept` and `asq reject` be idempotent?** Default: yes. Accepting an already-accepted question
   exits 0 with a note; rejecting an already-rejected question exits 0 with a note.
6. **Should the `priority` field be settable after intake?** Default: no, it is set at intake from `--priority`
   or defaults. Changing it requires writing a new record, which is a person's action outside ASQ's commands.
7. **Should `asq answer` accept multiple question IDs at once?** Default: no, one question ID per call. A person
   may call it multiple times.
8. **Should `asq export` include questions with no answer?** Default: no, only questions with at least one answer
   are exported.
