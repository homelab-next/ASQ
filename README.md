# ASQ

ASQ (Analytical Structured Questions) is a register of the questions we need answered and do not yet have answers to: priority
intelligence requirements, critical information requirements, friendly force information requirements and requests for
information. Each question says who asks, who may answer, what it blocks and how urgent it is. An answer is recorded with its
provenance when one comes; an open question is the normal state, not a fault.

Apache-2.0. Python 3.11 or later, standard library only. Package `asqlib`, command `asq`.

**ASQ takes no action.** It keeps records and prints. An answer is a claim until a person accepts it, and even then
`accepted-stated` is a claim written in a file by someone who typed a name: it is not an authenticated decision, and nothing is
done because of it.

**Status: usable for exercises only. It has not been reviewed by a person.** Stages A and B of the design (`docs/design.md`, overridden
where `docs/decisions.md` says so) are built: the four records, the `asq-ask/1` hand-off, intake (`ask`, `collect`), assignment,
answers (a model's is always `suggested`), stated decisions, the `asq-context/1` hand-back (`export`), computed states with
`--as-of` expiry, the `blocks` check against catalogue snapshots, the danger screen, the private overlay, the read-only MCP
server, invented scenarios, a seeded fuzz and an independent checker that shares no code with the library.

Not built: authenticated decisions (the host's work, so `accepted` and `rejected` do not exist yet), reading questions out of
another library's plan document, sub-questions and a scheduled review agent.

Real questions live in your own data folder, never in this repository, which ships invented examples.

## Try it

From a checkout, run `python3 -B -m asqlib` where this page says `asq`. Without `--data`, the invented examples are read and a
command that writes only says what it would do.

```sh
asq describe --json
asq list --state answered   # two answered questions
asq get ASQ-0001 --as-of 2026-12-01   # state: expired (due before the date, no accepted-stated answer)
asq gaps --as-of 2026-12-01   # five questions without an answer
asq export --for hunt --as-of 2026-12-01   # answers for one library, labelled stated or suggested
asq check   # exit 3: no problem, one note (staleness is not known without a snapshot)
asq get ASQ-9999   # exit 2: an unknown ID, with the nearest valid IDs
```

Exit codes: 0 done; 3 served but incomplete; 1 refused or a failed check; 2 input not known or unreadable.

## Commands

| Command | What it does |
|---|---|
| `asq describe` | the library's commands and version |
| `asq catalogue` | the catalogue of the library's questions |
| `asq get` | one question, answer or decision |
| `asq list` | questions, filtered by kind, state, priority, library or text |
| `asq gaps` | questions with no usable answer, or expired |
| `asq check` | the independent checker over the data folder |
| `asq export` | the `asq-context/1` document of one library's answered questions |
| `asq scenarios` | the invented end-to-end runs |
| `asq ask`, `asq collect` | store one question, or read `asq-ask/1` hand-off files |
| `asq assign` | say who is asked |
| `asq answer` | record an answer, with who, when and evidence |
| `asq accept`, `asq reject` | record a person's stated decision on an answer |

The first eight only read. The rest write only into `--data DIR`, and each write is checked first.

## What it does not do

No network contact, no credentials, no change to any system. It never writes into the private overlay or into another library.
A person or the host places an exported file.

## Where it sits

ASQ is the structured question register of the family: libraries, agents and people hand it questions and it prints answers back
as context for the library that asked. See [the family page](https://github.com/homelab-next/HUB/blob/main/docs/family.md).

## Read more

- `docs/usage.md`: every command with its options, the records, intake, answers and decisions, the overlay and the MCP server
- `docs/design.md`, `docs/decisions.md`, `docs/notes.md`, `docs/outline.md`: the design, rulings and settled points
- `docs/context.md`: the private overlay
- `docs/contract.md`: the family's shared library contract
- `docs/testing.md`: the tests

Tests: `python3 -m unittest discover -t . -s tests`

Before a push: `tools/check` (leak scan, copies, the suite); `tools/install-prepush-hook.sh` runs it on every push.
