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
2. **Two hashes.** Design 1.1 says `content_hash` is "the SHA-256 of the canonical JSON of the question's fields" and 1.2/1.3 say
   `question_sha256` is "of the question's canonical JSON". `content_hash` is the hash of the duplicate key,
   `{kind, text (folded), blocks (sorted)}`, so a duplicate is exactly a question with the same `content_hash`; `question_sha256`
   and `answer_sha256` are the hash of the record's canonical JSON over the keys the schema defines (a hand-added key changes
   neither the hash nor any state; a hand edit of a defined field makes what is bound to it stale).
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
7. **The `blocks` check.** LEARN's 4.6 rule as design 2.7 restates it: an entry is split at the first `:`; the part after it is
   split at every character not in `A-Z a-z 0-9 . _ : @ -`, one trailing `.` stripped from each piece, and each piece equal to an
   item ID of the snapshot (same case) is a match; the token is compared without regard to case. One match: checked. None or
   several: the gap notes of 2.7. No snapshot for the token: the defaults row. The design stores one `item_sha256` and one
   `catalogue`, so a question with MORE THAN ONE `blocks` entry is never checked (`blocks: not checked (more than one entry: one
   item hash is stored)`), though each entry that has a snapshot still gets its gap note; an entry with no `:` is
   `blocks: not checked (an entry is not of the form <token>:<id>)`. A question with no `blocks` has no row.
8. **Staleness of a checked question** needs the item ID, which is not a stored field: it is found again by matching `blocks[0]`
   against the snapshot on the read. No match is `stale: the item is no longer in the <token> catalogue` (not known when the
   snapshot was cut or has items left out); more than one match is stale with a "person must choose" note; one match with
   another hash is `stale: the target content has changed since this question was written`. `get`, `list` and `gaps` take
   `--catalogue` (design 7.1 gives them none, 2.7 needs it). The MCP tools take none, so they always say not known.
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
    with a note that it counts for nothing. Design 1.4 says `reason` is null for an accept, 4.1 gives `accept` an optional
    `--reason`: it is stored when given. Deciding the same word again on an answer a decision of that word already counts for
    writes nothing, exits 0 and names the decision (owner question 5, default yes); the opposite word writes a new decision and
    the later date (then the higher number) counts. A model's answer may be accepted by a person: the answer says so in a note.
15. **A stale answer or assignment.** An assignment is bound to the question's hash (1.2) but 5.1 does not say whether a stale one
    assigns: it does not. A stale answer and the decisions on it count for nothing and are listed as `stale` among the question's
    related records.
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
    null (a note says so: nothing reads a clock). A question with several answers shows the accepted one (the later accept), else
    the latest current one. Superseded questions and stale answers are left out, with a note for the stale. Each entry adds
    `state`, `answer_id` and `by_model` to the fields of 1.6. At most 200 questions; the rest are counted. `asked-by` is compared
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
24. **The checker hook.** `asqlib/checkhook.py: check_before_write(folder_view) -> list[str]` returns `[]` for now.
    `folder_view` is a dict from a path inside the data folder (`questions/ASQ-0001.json`) to the text of that file, for the four
    record folders, with the records about to be written put in: the folder as it would be. It is called once for each write
    command, before the first record of the command is written, never by a read or a dry run. When it returns lines it is called
    once more with the folder as it is, and only the lines the folder did not already have refuse the write (exit 1
    `rejected`, `error.problems`, nothing written); a damaged folder is not made to refuse every later write.
25. **The overlay** (docs/context.md): `asq/catalogues/<token>.json` (as `--catalogue`; the command line wins for a library),
    `asq/deciders.toml` (when it is there, `--by` of `accept` and `reject` must be a listed name; a file that cannot be read names
    no one) and `asq/routing.toml` (`[routing]` kind = "role": `assign` to another role adds a note, never a refusal and never fills
    a field). Design 9 names "local review rules"; those are the deciders list. Nothing in it sets a state, a trust word or a gate.
26. **The MCP server** re-reads the data folder on every call (a record written meanwhile shows at once), enforces 600 calls a
    minute with a monotonic clock in the server process only (a clock never reaches an output byte), and its tools take `as_of`
    and, for `asq_list`, `for_library` and `answerable_by`. No tool records anything, takes a person's name, a path or a folder.
27. **Scenarios** (`asq scenarios`, `asqlib/data/scenarios/`): twelve runs with the exit of every step, notes and text each
    answer must or must not hold, hand edits (a changed question or answer, two files with one ID) for what only a person can do,
    and the states and standings the run must end in. Design 12.4 names a break of the stored folder that an independent checker
    must refuse; there is no checker yet (another author writes it), so the breaks are hand edits whose effect on the states is
    held by the expected states and standings. `over-cap` is held by `tests/test_bounds.py` (101 files need no folder of files).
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
