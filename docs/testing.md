# ASQ: the tests

Run them all (about 20 seconds):

    python3 -m unittest discover -t . -s tests

One file: `python3 -m unittest tests.test_fuzz`. Nothing is left in a temporary folder (`tests/test_tmp_hygiene.py` holds that,
and every test makes its folders through `tests/support.py`, which removes each by its exact path).

## How the suite is organised

| Files | What they hold |
|---|---|
| `test_text`, `test_canon`, `test_danger` | the one-line reading, the hash, the danger screen |
| `test_store`, `test_state`, `test_snapshot`, `test_write` | the records, the computed state table in the order of docs/decisions.md, catalogue snapshots, write-once and the checker hook |
| `test_cli_read`, `test_contract`, `test_mcp` | the read commands, the family's shared contract test (copied unchanged but for `RUN`), the MCP server |
| `test_intake`, `test_act`, `test_export`, `test_context` | each write command: every row of the design's tables, hostile input, refusals, the blocks check, the overlay |
| `test_examples`, `make_examples.py` | the shipped example folder is made by running the library; a test makes it again and compares the bytes |
| `test_scenarios` | the twelve invented end-to-end runs (`asq scenarios`) |
| `test_fuzz`, `randomask.py`, `oracle.py` | the seeded fuzz and the independent oracle of the state table |
| `test_bounds` | each cap, at the cap and one past it, with a time budget |
| `test_docs` | every README command runs with the exit it says; the first screen says what the library is and is not |
| `test_tmp_hygiene` | no test makes a temporary folder except through the helper; a slice of the suite leaves a temporary folder empty |

## The fuzz

`ASQ_FUZZ=N` sets how many seeds (default 70), `ASQ_FUZZ_START=K` the first seed; with
`ASQ_FUZZ` set the run prints the share of each exit code at the end. A seed makes hostile hand-off files (TOML and JSON, cut,
mistyped, with hidden characters, look-alike letters, planted instructions, over-long texts, addresses in the documentation
ranges), maybe a catalogue snapshot, and hostile arguments, drives them through `collect`, `ask`, `assign`, `answer`, `accept`,
`reject` and `export`, and holds: never a traceback or an internal fault, never exit 1 (a design refusal that is not driven
aside), every answer in the envelope of the contract, the states shown equal those of `tests/oracle.py` as of three dates, and
the same files in the reverse order store the same bytes.

## The independent checker

`asqlib/lint.py` is written from the design alone (`tests/test_lint*.py` and `tests/lintdata.py`, a clean folder built by hand,
are its tests; an AST test holds that it imports only the standard library and no `asqlib` module). It is wired in three ways:
`checkhook.check_before_write` (every write is checked before it is kept), `asq check`, and the tests: every `--json` answer of
`tests.support.inproc` and `run_json` goes through `lint.check_answer`, every export through `lint.check_context`, and every
state shown must equal `lint.derive_states`. `tests/test_rulings.py` holds one test for each ruling of the reconciliation
(docs/decisions.md). The scenarios' deliberate breaks must be refused by the checker (`tests/test_breaks.py`), and the fuzz
asserts that the folder lints with no hard problem after every command.
