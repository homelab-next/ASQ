# ASQ: notes from the build

## Design points settled while building

Where the design is silent, contradicts itself or cannot be built as written, the cautious reading was built. The rulings of the
sibling library LEARN (its docs/notes.md R1 to R21) were applied wherever the same question arose: a tab is white space folded to
one space (R5); a text that imitates `[withheld: ...]` is withheld as `obscured` (R21); a note that begins `cut:` makes the answer
`cut: true` and is counted in `data.more` (R17); records are written once and atomically; without `--data` a writing command is a
dry run over the shipped invented examples; `gap_notes` and `defaults` are stored on the record (R4); a decision answer names its
state `question_state` (R19, the `<thing>_state` rule); the overlay reads only `asq/`, adds caution only and marks answers private.

1. **The default data.** Without `--data` the shipped invented examples are read (`private: false`); with it the answer says
   `private: true`. `ask`, `collect`, `assign`, `answer`, `accept` and `reject` without `--data` write nothing and say which ID
   they would take (`written: false`), still refusing what they would refuse; this lets `describe` carry an example of each.
2. **One hash of a question (R1, R2).** `content_hash` is the SHA-256 of the canonical JSON of the sixteen fields of design 1.1 (the
   record without `content_hash`); it is the question's hash, so `question_sha256` of an assignment and an answer is that value.
   `answer_sha256` is over the twelve fields of design 1.3. A key that is not one of them changes no hash and no state; a hand
   edit of a listed field makes the hash not recompute (Q05) and what is bound to it stale. A duplicate is found by (kind, folded
   text, sorted blocks), computed when needed, not by a hash.
3. **`--date` is required** on `ask`, `collect`, `assign`, `answer`, `accept` and `reject`. Design 1.1 says `created` is "supplied
   by the caller" but the commands name no argument for it on `ask` and `collect`; nothing here reads a clock.
4. **A person's arguments are checked, a file's rows degrade.** Design 2.4 says nothing is refused, but a typo on the command line
   should be seen: a bad `--priority`, `--due`, `--triage` or `--date` of `ask` is exit 2 `bad-input` and nothing is stored. The
   same oddity in a hand-off row is kept with a gap note or a default. An unknown `--kind` is kept as `other` (design 2.4).
5. **Missing words.** A kind that is absent is `other` with the gap note `kind not stated, kept as other` (2.4 names only the
   unknown kind). `--text` absent: the `--why` text is used (2.1) and the row `text: taken from why (default)` says so; with
   neither, the text is empty and `question text not stated` is noted. An empty question is allowed; a second empty question of
   the same kind is a duplicate. An unknown priority is read as `normal` (gap note and defaults row); a `due` that is neither a
   date nor `standing` is null with a gap note; so is a `triage` that is neither word. A TOML date is accepted as a `due`.
6. **`replaces`.** Design 1.9 says a changed question is a new one naming the one it replaces, but `ask` has no argument for it.
   `ask --replaces ASQ-NNNN` and a `replaces` key of a hand-off row were added. On `ask`: not a stored question is exit 2
   (`unknown-id`, with the nearest); one already replaced is exit 1; in a hand-off row either is read as none with a gap note. A
   replacement of a replacement names which of them it replaces.
7. **The `blocks` check (R6).** LEARN's 4.6 rule as design 2.7 restates it: an entry is split at the first `:`; the part after it is
   split at every character not in `A-Z a-z 0-9 . _ : @ -`, one trailing `.` stripped from each piece, and each piece equal to an
   item ID of the snapshot (same case) is a match; the token is compared without regard to case. Each entry has its own row in
   `block_checks` (`ref`, `checked`, `catalogue`, `item_sha256`, `reason`): one match is checked; none or several give the gap
   notes of 2.7; no snapshot for the token gives the defaults row; an entry with no `:` is
   `blocks: not checked (an entry is not of the form <token>:<id>)`. A question with no `blocks` has `block_checks: []`.
8. **Staleness of a checked reference** is read from its row (`ref`, `catalogue.library`, `item_sha256`): the reference is matched again
   against the snapshot on the read. No match is `stale: the item is no longer in the <token> catalogue` (not known when the
   snapshot was cut or has items left out); more than one match is stale with a "person must choose" note; one match with
   another hash is `stale: the target content has changed since this question was written`. With several checked rows the worst
   word is the question's. `get`, `list` and `gaps` take `--catalogue`. The MCP tools take none, so they always say not known.
9. **When a read or write exits 3.** A note about the data folder (a file left out, a duplicate ID, an unknown key, a missing or
   mistyped field, a reference to a record that is not stored), a snapshot that could not be read, a cut, a hand-off row that is
   not a table, or a stale answer, assignment or decision on the record that is read. A gap note stored on a new question is
   content, not incompleteness (exit 0), as in LEARN; design 7.2 lists "a gap" under exit 3 but 7.1 names only cuts and stale
   blocks for `ask`.
10. **`--as-of`** is given to `get`, `list`, `gaps` and `export` (design 7.1 gives it to `gaps` and `export` only; the MCP tools
    take `as_of`). Without it no question is expired and a note says so whenever a question's state is shown
    (`expiry was not checked: no --as-of date was given, so no question is shown as expired`). A bad date is exit 2.
11. **`gaps`** (design Q3, both): every question that is `open`, `assigned`, `expired` or `rejected-stated` (no answer a person has
    not rejected), type `no-answer` or `expired`, plus `question-stale` rows with a snapshot. Superseded and accepted questions are
    not gaps. A gap is the content, so a folder with gaps exits 0.
12. **`list` covers questions** (the records with a lifecycle state). `--kind` is the question's kind (`PIR`...), compared
    case-folded; `--for-library` is the questions whose `asked-by` is that token (the same match `export --for` makes);
    `--answerable-by` matches that field; `--query` needs every word to be part of the ID, kind, text, why, asked-by,
    answerable-by or a block (each row says which words matched). A state or priority that is not a word is exit 2.
13. **Which answer a decision is on.** `accept` and `reject` take the question's ID (design 7.1) but a decision is on an ANSWER:
    the latest (highest number) current answer, or the one `--answer ANS-NNNN` names (not a current answer of that question is
    exit 2 with its current answers). A question with no current answer is exit 1 (`rejected`).
14. **Decisions.** `accept` of a superseded question is exit 1 (the question that replaces it is named); `reject` of one is written
    with a note that it counts for nothing. `reason` of an accept is optional (R4): stored when given, else null. Deciding the same word again on an answer a decision of that word already counts for
    writes nothing, exits 0 and names the decision (owner question 5, default yes); the opposite word writes a new decision and
    the later date (then the higher number) counts. A model's answer may be accepted by a person (R5): the decision is `accepted-stated`, the answer keeps
    `by_model: true`, and an export entry is `stated` with `by_model: true` and a note that a model drafted it.
15. **A stale answer or assignment (R11).** A stale answer and the decisions on it count for nothing and are listed as `stale` among the
    question's related records. A stale assignment still makes `assigned`, as the table of 5.1 says (it names the question), and is
    served with a note: the table's stale rule is for answers.
16. **Standings of a decision**: `counts`, `outweighed`, `stale` (its answer's hash differs, or its answer is stale),
    `superseded` (its question is), `orphan` (names no stored answer, or an answer of another question), `unrecognised`.
17. **Trust.** A question is `skeleton` while it has no current answer and `drafted` after; every other record is `drafted`.
    Nothing is higher: a file cannot make anything `reviewed` or `tested`.
18. **Evidence.** Design 3.2 says no URL, no path, no host name; it does not say what happens to one. A `--evidence` entry that
    holds `://`, a `/`, a `\`, an `@`, an IPv4 address or a dotted host name (a label of letters at the end) is exit 2
    `bad-input` and nothing is stored; a 64-digit hash always passes; at most 20 are stored, the rest counted (`cut:`, exit 3).
    No evidence is the gap note `evidence not stated`. Confidence defaults to `medium`, or `low` for `--by-model` (the defaults
    rows say which).
19. **Export.** Design 7.1 says the answer is `library-answer/1`, decisions.md says it prints an `asq-context/1` document: the
    answer's `data.context` is the document, and `--document` prints it alone. The document's `generated` is the `--as-of` date or
    null (a note says so: nothing reads a clock) (R10). A question with several answers shows the accepted one (the later accept), else
    the latest current one. Superseded questions and stale answers are left out, with a note for the stale. Each entry holds the fields of 1.6 (R9): the ten, `state`, `answer_id` and `by_model`. At most 200 questions; the rest are counted. `asked-by` is compared
    case-folded.
20. **The danger screen** lives in `asqlib/danger.py` (the rows of LEARN's, without its `changes-state` row), not in
    `rules/danger.toml` (design 8.3): it reads no file at run time and cannot be left unloaded. The pinned public vocabulary and
    the fixed wordings are never withheld; only an exact match is pinned. Stored text is clean (the one-line reading); the screen
    acts when it is shown; a hidden character makes a text `obscured`.
21. **Files.** A hand-off file larger than 1 MiB, a link, a folder, a pipe or a file that is not there is left out and named by
    its base name (screened), never a path. `collect DIR` is therefore left out (owner question 1, default no). A byte order mark is
    accepted. At most 100 files (design 2.6), and, since the design sets none, at most 1000 question rows a call: the rest are
    counted (`cut: N question rows not processed`). A file whose `questions` is not a list, or is empty, is read and stored as
    nothing, with a note; a row that is not a table is left out, counted and noted (exit 3). A top-level or row key that is not in
    the closed list is a note (a gap note on the question).
22. **Duplicates** are found against every stored question, superseded ones included, and within one call. The same content with
    another priority, due, asker or `why` is a duplicate; with another kind or other blocks it is not.
23. **Two files with one ID** (1.8): neither is served; `get` of the ID is exit 1; the number still counts for the next ID (as
    does the number in the name of a file left out); any write is exit 1 until a person removes one, said before anything is
    written.
24. **The checker hook (R22).** `asqlib/checkhook.py: check_before_write(folder_view) -> list[str]` runs the independent checker
    (`lint.check_files`) over `folder_view`, a dict from a path inside the data folder (`questions/ASQ-0001.json`) to the text of that
    file, for the four record folders, with the records about to be written put in: the folder as it would be. It returns the HARD
    problems only. It is called once for each write command, before the first record of the command is written, never by a read or
    a dry run. When it returns lines it is called once more with the folder as it is, and only the lines the folder did not
    already have refuse the write (exit 1 `rejected`, `error.problems`, nothing written); a damaged folder is not made to refuse
    every later write. `asq check` runs the same checker over a folder.
25. **The overlay** (docs/context.md): `asq/catalogues/<token>.json` (as `--catalogue`; the command line wins for a library),
    `asq/deciders.toml` (when it is there, `--by` of `accept` and `reject` must be a listed name; a file that cannot be read names
    no one) and `asq/routing.toml` (`[routing]` kind = "role": `assign` to another role adds a note, never a refusal and never fills
    a field). Design 9 names "local review rules"; those are the deciders list. Nothing in it sets a state, a trust word or a gate.
26. **The MCP server** re-reads the data folder on every call (a record written meanwhile shows at once), enforces 600 calls a
    minute with a monotonic clock in the server process only (a clock never reaches an output byte), and its tools take `as_of`
    and, for `asq_list`, `for_library` and `answerable_by`. No tool records anything, takes a person's name, a path or a folder.
27. **Scenarios** (`asq scenarios`, `asqlib/data/scenarios/`): twelve runs with the exit of every step, notes and text each answer must or
    must not hold, hand edits (a changed question or answer, two files with one ID) for what only a person can do, and the states
    and standings the run must end in. The deliberate breaks of design 12.4 are held by `tests/test_breaks.py`: on the end state of
    every scenario more than thirty breaks are each refused by the independent checker and by the write guard, and the output
    breaks by `check_answer` and `check_context`. `over-cap` is held by `tests/test_bounds.py`.
28. **The example folder** is made by running the library (`tests/make_examples.py`, byte-compared by a test); it covers every
    state: `ASQ-0001` answered (expired with an `--as-of` after 2026-02-01), `0002` and `0008` accepted-stated (`0008` after a
    reject and a later accept of another answer), `0003` superseded, `0004` assigned, `0005` rejected-stated, `0006` and `0009`
    open, `0007` answered by a model and stale against the shipped hunt snapshot. A stale decision and a stale answer need a hand
    edit, so they are scenarios and test fixtures, not shipped.
29. **The fuzz** (`tests/randomask.py`, `tests/test_fuzz.py`, `tests/oracle.py`) drives hostile hand-off files, snapshots and
    arguments through collect, ask, assign, answer, accept, reject and export, then compares the states `list` shows (as of three
    dates) with those of an oracle that imports nothing of the package; the files given in the reverse order must store the same
    bytes.
30. **Owner questions of the design** (default answers built): `collect` takes files only (1); no `asq_ask` tool (4); `accept` and
    `reject` are idempotent (5); a priority is never changed after intake (6); `answer` takes one ID (7); `export` leaves out
    questions with no answer (8).

# ASQ: notes

## Checker: invariants and how each is checked

`asqlib/lint.py` re-derives everything from the stored records and shares no code with the library. "Records" means
`check_folder`; "answer" means `check_answer` (a command's `library-answer/1` JSON) or `check_context` (an `asq-context/1`
export); "not checkable" says why.

| Q | How | Check |
|---|---|---|
| Q01 | records | `ASQ-\d{4,}`, equals the file name, unique per folder; kind in PIR/CCIR/FFIR/RFI/other (an unknown stored kind is a problem) |
| Q02 | records | the same for `ASG-` |
| Q03 | records | the same for `ANS-` |
| Q04 | records | the same for `DEC-` |
| Q05 | records | `content_hash` recomputes over the question's defined keys but itself (the original fourteen are also read, with a note) |
| Q06 | records | duplicate by (kind, case-folded one-line text, sorted blocks); a question with no text is a note |
| Q07 | records, answer | no `state`, `trust_status` or `stale` key at any depth; a shown state equals the derived one (Q08) |
| Q08 | answer | any dict with an ASQ id and a `state` equals `derive_states`; without `--as-of` the notes say expiry was not checked |
| Q09 | records, answer | a decision whose `answer_sha256` is not the answer's hash is a stale note, not a problem; a shown one needs a "stale" note |
| Q10 | answer | a shown `accepted-stated` or `rejected-stated`, `stated` mark or live decision needs "stated" in the notes; `accepted` or `rejected` as a state is a problem |
| Q11 | records | a decision has `by`, a real `date`; a reject has a reason. `asq accept` and `reject` as commands: not checkable (arguments are not stored) |
| Q12 | records, answer | no `reviewed`/`tested` key; a shown trust word is only skeleton or drafted |
| Q13 | answer | an unaccepted or model answer is shown with `suggested`; `answer_status` agrees with the derived state. "Never replaces a person's answer": not checkable (an answer has no replace link) |
| Q14 | not checkable | needs the files given to `collect`, which are not stored |
| Q15 | not checkable | exit codes of intake and the input files are not in the data folder |
| Q16 | records | every string at most 1000 characters; lists at most 100 (evidence 20, gap notes 20, blocks 20) |
| Q17 | records | a stored text that is not its own one-line reading (NFKC, no format character, one space, trimmed) is a note |
| Q18 | records, answer | a stored text imitating `[withheld: ...]` is a note (it will be withheld as obscured); a shown placeholder names one of the seven classes and the notes say which field. The danger patterns themselves: not checkable (`rules/danger.toml` is the library's) |
| Q19 | answer | no traceback text in the output; "on standard output" itself is not checkable |
| Q20 | answer | no clock time, absolute machine path, host or user name; no random number, locale or dictionary order: not checkable from one output |
| Q21 | records, answer | every date is a real `YYYY-MM-DD` (`due` also `standing` or null; an assignment's `due` only a date or null); `generated` of an export; `--as-of` |
| Q22 | answer | a `describe` document shows no record of the data folder; that it reads no folder: not checkable |
| Q23 | answer | a `describe` tools list has no tool for a writing command, every tool `readOnlyHint: true`, no person's name argument |
| Q24 | not checkable | the overlay is not in the data folder |
| Q25 | answer | a stale decision shown needs the stale note |
| Q26 | not checkable | an exit code, not in the document |
| Q27 | answer | the envelope keys and types; `describe`'s `action_effect` of each command; the `asq-context/1` header |
| Q28 | answer | `ok: false` carries `error.code` and `error.message`, the code one of the contract's; exit 2: not checkable |
| Q29 | records, answer | `cut: true` needs `data.more >= 1`; caps on lists |
| Q30 | not checkable | an import check of the library's modules, not of its data; the checker's own imports are tested |
| Q31 | records | `priority`/`confidence` default rows say the stored value; unchecked blocks have a `blocks: not checked (no catalogue for T)` row; the gap-note wordings are expected where the record shows the cause |
| Q32 | records, answer | an assignment's, answer's and decision's `question`, and every question id shown, is stored |
| Q33 | records | a decision names a stored answer (and a stored question) |
| Q34 | records, answer | no control or format character, tab and newline included, in any stored or shown string |
| Q35 | records, answer | evidence entries are 64 lower-case hex digits or a locator (no URL, path or host); an output holds no machine path, clock, host or user |
| Q36 | records | `replaces` names a stored other question and makes no cycle. "Written once, never edited": not checkable from a folder |
| Q37 | answer | a note "cut:" with `cut: false`, or `data.more` with `cut: false`, is a problem |
| Q38 | records | as Q01 to Q04 |
| Q39 | records | the hashes recompute (Q05); a bound hash that does not is stale (Q09, Q43); no float anywhere (an unreadable file) |
| Q40 | records | checked: a `catalogue` object, an `item_sha256`, blocks of that library; against a supplied snapshot of the same content the item and its sha agree |
| Q41 | records | unchecked with a catalogue object needs a gap note or defaults row that says why |
| Q42 | records | no snapshot supplied for a checked question: a note says staleness is not known; a snapshot of another content that lacks the item or differs: a stale note. Output: a checked question shown needs that note |
| Q43 | records, answer | a `question_sha256` that matches no hash of the question is a stale note; a shown one needs a stale note |
| Q44 | answer | a model answer shown as stated needs an accepting decision that stands |
| Q45 | not checkable | it prints only; no file is read to prove that |

## Checker: design points

Where the design is silent or contradicts itself, and the reading taken. A problem only where the design clearly says so.

1. **What a question's hash is (R1).** One value: the hash over the sixteen fields of design 1.1, stored as `content_hash` and bound by
   `question_sha256`. The fourteen-field and whole-record readings the checker once accepted are gone.
2. **Answer hash (R2).** Over the twelve fields of design 1.3; an unknown key changes nothing and is a note.
3. **Which fields may be missing.** The design lists all fields, but "nothing required or refused". Missing `text`, `why`,
   `asked-by` (null or empty, with their gap note) are not problems. Missing `kind`, `priority`, `blocks`, `due`, `replaces`,
   `created`, `content_hash`, `answerable-by` is a problem; missing `defaults`, `gap_notes`, `triage` or the three 2.7
   fields is a note.
4. **Unknown vocabulary words (R3).** Kind: kept as `other` with a note and never refused, so a stored unknown kind is a note. Priority,
   confidence and triage: a note. A decision word outside accept/reject is a problem.
5. **`accept` and its reason (R4).** Optional text or null for an accept, neither is a note; reject without a reason is a problem.
6. **Model answers (R5).** A person's accept makes one `accepted-stated`; it keeps `by_model: true`; the export is `stated` and says a model
   drafted it. With no decision, `stated` is a problem.
7. **Several answers on one question** and which one an export shows: silent. An entry must equal some stored answer of
   the question; `stated` only if that answer's decision stands and the question is accepted-stated.
8. **"Stale answer" in the state table.** Read as: an answer bound to an old hash counts for nothing in every row
   (answered, rejected-stated, accepted-stated), as 5.1 says in its last paragraph.
9. **A decision on a superseded question** counts for nothing and gives no note: the table says so, it is not a fault.
10. **Dates in a rival decision** that are not dates sort first (lowest); the DEC number then decides.
11. **Assignments (R11).** A stale assignment (hash differs) is a note; an assignment of any hash still makes `assigned`.
12. **Blocks with several entries (R6).** One row of `block_checks` for each entry, in order; a checked row proves itself (catalogue of the
    entry's library, an item hash), an unchecked row has a reason.
13. **Same snapshot, different item.** When the supplied snapshot has the same `content_sha256` the question names and the
    item is missing or differs, that contradicts Q40 and is a problem; a later snapshot gives a stale note (2.7).
14. **No snapshot on a read (R7).** One note for the folder (Q42), so a folder with a checked question exits 3 without `--catalogue`;
    the library says it once in an answer.
15. **Duplicates (2.5/Q06) with no text (R12).** Two questions with no text and one kind are duplicates, as the design says: the rule is
    on (kind, folded text, sorted blocks), whatever the text.
16. **`--as-of` in `check_answer`.** With none given, a shown state needs a note that expiry was not checked, and a shown
    `expired` is accepted when the question has a date due (the checker cannot know the date).
17. **Tab and newline.** A stored tab or newline is a problem (family ruling); text not equal to its one-line reading is a
    note, because the design says "folded before display", not before storing.
18. **Paths in text (R18).** A record's text may mention a path (it is data the danger screen reads); in an output only this machine's
    places (home, temporary, data folder, working folder, a user folder of a drive) are a problem. Evidence is stricter (R17): a
    slash anywhere is a path, four dotted numbers are a host address.
19. **`asq-context/1` entries.** Missing questions that were asked by the library and have an answer are not a problem
    (silent on stale or superseded ones); a question not asked by that library is.
20. **Gaps in numbering** are kept by design (1.8): never reported.
21. **Q07 versus unknown keys.** `state`, `trust_status`, `stale` are problems at any depth; `reviewed` and `tested` as keys
    too (anti-goal: a data file claiming status). Any other extra key is a note.

## Reconciliation: who was wrong

Made 2026-12-08 when the library (stages A and B), the independent checker, the example data and the design were set side by side
(the model is LEARN's R1 to R21). Each ruling is judged from the design text; docs/decisions.md overrides; where the design was silent
or contradicted itself it was amended (docs/design.md) and the ruling recorded in docs/decisions.md. `tests/test_rulings.py` holds one
test for each.

- **R1. The question's hash.** Design 1.1 said `content_hash` is over "the question's fields", 1.2 and 1.3 that `question_sha256` is over
  "the question's canonical JSON". The library made `content_hash` the duplicate key and the hash of the whole record another value;
  the checker accepted three readings. Both were wrong; the design now lists the sixteen fields and says it is the ONE hash.
- **R2. The answer's hash.** Both agreed (twelve keys) but the design did not say: it does now.
- **R3. An unknown kind.** decisions.md: kept as `other` with a note, never refused. The checker was wrong (a hard problem); now a note.
- **R4. Accept's `reason`.** Optional text or null. The checker was wrong (a note); the library was right.
- **R5. A model's answer a person accepted.** The library was right (`accepted-stated`, `by_model` kept); the export lacked the sentence
  that a model drafted it (library wrong: now a note) and the checker took an accepted model answer shown as suggested for fine
  (checker wrong: it is `stated`).
- **R6. A question with several `blocks`.** The library never checked it (one hash per question): wrong. `block_checks`, one row for
  each reference with its own result and reason (design 2.7 amended).
- **R7. Q42.** One note per folder when no snapshot is supplied for a checked question (the checker's reading kept; the library's
  per-answer note is the same fact). Both right; the design says so.
- **R8. The confidence default row.** The checker did not know the library's wording for a model's answer: wrong; both are the design's.
- **R9. Export entry fields.** The checker refused `state`, `answer_id` and `by_model` as unknown keys: wrong; the design lists them.
- **R10. `generated` of an export.** Null when no `--as-of` was given (nothing reads a clock): the checker called it not a date, wrong.
- **R11. A stale assignment.** Design 5.1's table says a stored assignment naming the question gives `assigned`; the library (and the
  oracle) did not count a stale one: wrong. It assigns and is noted.
- **R12. Duplicates with no text.** The design's rule is on the triple whatever the text: the checker made it a note, wrong.
- **R13. A dry run.** It names the ID it would take; the checker took that for a record shown but not stored: wrong.
- **R14. The expiry note.** Any answer that shows a state without `--as-of` says expiry was not checked (5.1): `ask` did not: wrong.
- **R15. The word "stated".** `gaps` and `export` showed `rejected-stated` states with no note (Q10): the library was wrong.
- **R16. An answer's status in `get`.** Only in the text form: a reader of the JSON could not see `suggested` (Q13): the library was wrong;
  `data.answer_status` added.
- **R17. Evidence.** The checker let `a/b` and an address through while the library refuses them: the checker was wrong (too lenient).
- **R18. Paths in an output.** The checker called a drive path a problem in any text: wrong; only this machine's places.
- **R19. Two files with one ID.** The second file has another name; the checker did not read it: wrong. It reads `PREFIX-NNNN*.json`.
- **R20. The `library` of an export** is whoever asked (token, role or name): the checker wanted a lower-case token: wrong.
- **R21. A cut or withheld entry.** An export entry's text may be cut or withheld; the checker took it for another answer: wrong.
- **R22. Every write is checked.** `asqlib/checkhook.py` runs the checker; a hard problem a write would ADD refuses it (exit 1, the checker's
  reasons, nothing written); `asq check` runs it alone.
- **R23. Two answers that read alike.** An export entry names its answer by `answer_id`; the checker took the first stored answer with the
  same text, name and date (found by the 1,500-input fuzz, seven seeds): wrong; it follows `answer_id`.

## The two lists of design points agree

The builder's list above (30) and the checker's (21) were reconciled point by point:

| Checker | Builder | Outcome |
|---|---|---|
| 1, 2 | 2 | one hash of a question, one of an answer (R1, R2) |
| 3 | 4, 5 | a missing field is a note on a read and a problem in a stored record; a write never makes one |
| 4 | 4, 5 | an unknown kind is `other` with a note (R3); other words: a note |
| 5, 6 | 14 | R4, R5 |
| 7 | 19 | the accepted answer, else the latest current one; an entry must be a stored answer of the question |
| 8, 9 | 15, 14 | a stale answer counts for nothing; a decision on a superseded question counts for nothing |
| 10 | 14 | a date that is not a date sorts first, then the DEC number |
| 11 | 15 | R11: the checker was right |
| 12, 13 | 7, 8 | R6 |
| 14 | 8, 10 | R7 |
| 15 | 5, 22 | R12: the library was right |
| 16 | 10 | without `--as-of` a shown state needs the expiry note (R14) |
| 17 | 5 | a stored tab or newline is a problem; text not equal to its one-line reading is a note |
| 18 | 20 | R18 |
| 19 | 19 | an entry is a question the library asked and that has a current answer |
| 20 | 23 | numbering gaps are kept, never reported |
| 21 | 2, 20 | `state`, `trust_status` and `stale` at any depth are problems; `reviewed` and `tested` as keys too |

The outcome is folded into the design: 1.1 (the hash), 1.3, 1.4, 1.6, 2.5, 2.7, 3.3, 4.1, Q05, Q09, Q40 to Q43 and 12.1.
