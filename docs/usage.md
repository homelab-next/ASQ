# Using ASQ

The full command reference, moved from the README. In a checkout, run `python3 -B -m asqlib` where this page says `asq`.

## Commands and options

Every command takes `--json` (print the `library-answer/1` document), `--data DIR` (a data folder of stored records; without it
the invented examples shipped in `asqlib/data/examples` are read, and a command that writes only says what it would do) and
`--context DIR`.

```sh
asq describe --json
asq list
asq list --state answered --for-library hunt --json
asq list --kind PIR --priority high
asq list --query rota
asq get ASQ-0001
asq get ASQ-0002 --section why --json
asq get ASQ-0001 --as-of 2026-12-01   # the question is expired: due before the date, no accepted-stated answer
asq gaps --as-of 2026-12-01
asq catalogue --json
asq export --for hunt --as-of 2026-12-01
asq check   # exit 3: no problem, one note (the staleness of the checked questions is not known without a snapshot)
asq check --catalogue asqlib/data/catalogues/hunt-example.json --as-of 2026-12-01 --json   # exit 3: a stale item is a note
python3 -B -m asqlib.lint --data asqlib/data/examples --as-of 2026-12-01
asq get ASQ-0007 --catalogue asqlib/data/catalogues/hunt-example.json   # exit 3: the item it blocks changed since
asq get ASQ-9999   # exit 2: an unknown ID, with the nearest valid IDs
asq ask --kind RFI --text "Which hosts run the scheduler?" --why "Blocks the scheduled task plan." --asked-by hunt --date 2026-01-02   # a dry run
asq collect asqlib/data/ask/hunt-questions.toml --date 2026-01-02   # a dry run: nothing is written without --data
asq assign ASQ-0001 --to intel-desk --by "A. Lead" --date 2026-01-02 --json   # a dry run
asq answer ASQ-0001 --text "Two sites run it." --by "A. Analyst" --date 2026-01-02 --evidence "ledger line 14"   # a dry run
asq answer ASQ-0001 --text "A guess." --by draft-model --date 2026-01-02 --by-model --json   # a dry run: suggested, low confidence
asq accept ASQ-0001 --by "B. Reviewer" --date 2026-03-12   # a dry run: accepted-stated is a claim written in a file
asq reject ASQ-0001 --by "B. Reviewer" --date 2026-03-12 --reason "The wording is unclear." --json   # a dry run
asq get DEC-0001   # a stated decision, served with the note that it is a claim written in a file
asq scenarios
asq get ASQ-0009 --as-of 2026-13-01   # exit 2: not a date
```

`asq check [--data DIR] [--catalogue FILE]... [--as-of D]` runs the independent checker over the data folder: exit 0 clean, 3
only notes, 1 a problem (the answer's `error.problems` say which invariant, `Q05` and the like, and in which file), 2 the folder
cannot be read. Every write command runs it first on the folder as it WOULD be: a hard problem the write would add refuses it
(exit 1, the checker's reasons, nothing written); a problem the folder already had does not stop a later write, so a damaged
folder can still be added to and `asq check` says what is wrong. The checker also runs alone: `python3 -B -m asqlib.lint --data DIR`.

Exit codes: 0 done; 3 served but incomplete (a damaged or odd data folder, a stale answer or decision, a cut); 1 refused or a
failed check; 2 input not known or unreadable (an unknown ID, a data folder that cannot be read, a command line that cannot be
read). A traceback never reaches standard output.

## Records

Four records, each written once and never edited (a changed question is a new question that names the one it replaces):
`asq-question/1` (`ASQ-NNNN`), `asq-assignment/1` (`ASG-NNNN`), `asq-answer/1` (`ANS-NNNN`, bound to the question's hash, its `content_hash`) and
`asq-decision/1` (`DEC-NNNN`, a person accepts or rejects an ANSWER, bound to the answer's hash). IDs are the highest existing
number plus one. Nothing computed is stored: the state of a question is derived on every read, in this order: `superseded`
(another question names it in `replaces`), `accepted-stated`, `expired` (`due` before `--as-of`, no accepted-stated answer),
`answered`, `rejected-stated`, `assigned`, `open`. A typed name proves nothing: `accepted` and `rejected` wait for an
authenticated record from the host. An answer written against another version of its question, and a decision written against
another version of its answer, are stale and count for nothing; they are served with a note. A hand-added `state` field changes
nothing.

## Intake

`asq ask --text T --why W --kind K --asked-by A --date D [--priority P] [--due D|standing] [--answerable-by R] [--blocks
TOKEN:ID]... [--triage T] [--replaces ASQ-NNNN] [--catalogue FILE]... --data DIR` stores one question. `asq collect FILE... --date D
--data DIR` reads `asq-ask/1` hand-off files (TOML or JSON: a `questions` list of tables with `kind`, `text`, `asked-by` and
optionally `why`, `priority`, `due`, `answerable-by`, `blocks`, `triage`, `replaces`) as hostile input. A file is left out only
when it is not valid TOML or JSON, is not a table or does not say `schema = "asq-ask/1"`; every other oddity (a missing or
mistyped field, an unknown kind or key) is kept with a stated default or gap note on the question. The same (kind, folded text,
sorted blocks) is not stored twice. At most 100 files, 1000 rows, 20 blocks, 20 gap notes and 1000 characters a text are read, and
every cut is counted (exit 3). `--date` is required because nothing here reads a clock.

A `blocks` entry `<token>:<id>` is checked against `--catalogue FILE` snapshots (`library-catalogue/1`, read as hostile data):
exactly one item of the library's catalogue named gives a checked reference that records the snapshot and the item's hash; none,
several or no snapshot leaves it unchecked, with the reason stored. Each entry has its own row in the question's `block_checks`
(`ref`, `checked`, `catalogue`, `item_sha256`, `reason`), so a question may be checked for some entries and not for others. With no snapshot on a later read, staleness is
"not known", never fresh.

## Answers, decisions, hand-back

`asq answer ASQ-NNNN --text T --by N --date D [--evidence H]... [--confidence low|medium|high] [--by-model]`: evidence is hashes
and locators only (no URL, no path, no host name). A model's answer (`--by-model`) is stored with `by_model: true`, low
confidence unless said, and is `suggested` until a person accepts it: then it is `accepted-stated` and keeps `by_model: true`
(an export says both). `asq accept|reject ASQ-NNNN --by N --date D [--reason R] [--answer ANS-NNNN]`
writes a stated decision on the latest current answer (or the one named); reject needs a reason. Deciding the same again writes
nothing. Every output that shows a stated decision says it is a claim written in a file.

`asq export --for TOKEN [--as-of D] [--document]` prints the `asq-context/1` document of that library's answered questions
(`--document` prints it alone): accepted-stated answers are `stated`, every other `suggested`. ASQ never writes into the private
overlay or any library; a person or the host places the file.

## The private overlay, the MCP server

`--context DIR` (else `FAMILY_PRIVATE_DIR`): only its `asq/` folder is read, and only to add caution (`docs/context.md`); an
answer that read it is `private: true`. `python3 -m asqlib.mcp [--data DIR]` is a read-only MCP server over stdio with five tools
(`asq_describe`, `asq_get`, `asq_list`, `asq_find`, `asq_gaps`): no tool records anything or takes a person's name.
