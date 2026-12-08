# ASQ: Analytical Structured Questions — outline

Date: 2026-12-07. An outline for the owner to review, not a design. Framework: NIST SP 800-61r3 (April 2025)
information-sharing and preparation outcomes; the CSF 2.0 Identify and Govern functions.

## 1. Purpose

ASQ is the **structured question register** for the family. Every library already emits questions and gap notes —
`context.questions`, `incomplete` rows, `decision:` rows needing a person, `unknown` results in ASSESS — and nothing
collects, routes, tracks or answers them. ASQ gives each question an id, kind, asker, answerer, priority, due date,
a provenance-bearing answer, and a flow-back path as context to the library that asked. It **takes no action**: no
network contact, no credentials, no change to any system. An executor (a person, an agent framework or CASE) acts on
the answer; ASQ only holds the question and records what came back.

The three words, as jobs:

- **Analytical**: the question arises from analysis — a hunt gap, an incident hand-over, an audit finding, a strategy
  mismatch — not from a form. It names the plan or decision the question blocks.
- **Structured**: every question has the same fields, the same lifecycle (asked → assigned → answered → flowed back),
  and the same trust rules. No free-text pile.
- **Questions**: the unit is the question itself, not the answer. A question with no answer is still a record with a
  status and a due date.

In the intel cycle ASQ sits between **collection** (PATH reaches sources, CASE runs queries) and **dissemination**
(the answer reaches the executor). It turns "we do not know X" into a tracked task with an owner. In the family
lifecycle (HUNT → CLEAR → HARDEN → ASSESS, Strat2Task above) ASQ is a **side-channel**: any library may emit a
question, ASQ collects it, and the answer flows back as private context.

## 2. What it owns (and what it does not own)

ASQ owns: the question record, its lifecycle, its routing, its answer with provenance, and the flow-back of answers
as context. It owns the gap computation that says "this library emitted a question and nothing has answered it yet."

ASQ does **not** own:

- **HUNT**: hunt plans and evasion gaps. HUNT emits questions; ASQ tracks them.
- **CLEAR**: incident response plans. CLEAR emits questions at gates; ASQ tracks them.
- **HARDEN**: hardening measures. HARDEN emits prerequisite questions; ASQ tracks them.
- **ASSESS**: audit checks. ASSESS emits `unknown` results as questions; ASQ tracks them.
- **Strat2Task**: the strategy chain. It emits questions when a link is unconfirmed; ASQ tracks them.
- **PATH**: pivots and data sources. It does not emit questions; it is a source ASQ may query.
- **CASE**: the analyst workbench. It may display ASQ questions and accept answers; it does not own the register.

## 3. The objects

### 3.1 The item: a question, pulled by ID

One item per question. The ID scheme is `ASQ-<n>` (e.g. `ASQ-0001`), assigned sequentially at creation. Fields:

| field | rule |
|---|---|
| `id` | `ASQ-<n>`, unique, never reused |
| `kind` | `PIR`, `CCIR`, `FFIR`, or `RFI` |
| `asked-by` | who raised the question (a library token, a person's name, or a role) |
| `answerable-by` | who may answer (a role, a person, or a library token) |
| `why` | which plan, decision or gap this blocks; a reference like `hunt:T1053.005` or `clear:INC-0042` |
| `priority` | `critical`, `high`, `normal`, `low` |
| `due` | a date `YYYY-MM-DD`, or `null` |
| `state` | workflow state: `open`, `assigned`, `answered`, `flowed-back`, `expired` |
| `answer` | the answer text with provenance (who answered, when, against which hash) |
| `context-ref` | where the answer flows back: a library token and a section or item id |

### 3.2 Record format: `asq-question/1`

A JSON document with reserved keys per the contract (`schema`, `library`, `version`, `sha256`). An answer is
appended, not replaced: `answer` holds `{text, by, date, evidence_sha256?}`.

### 3.3 Sections

A question is one flat record. However, `get` may filter by `kind`, `state`, `priority`, or `answerable-by`.

### 3.4 Trust status

Computed from records that name a hash, never typed. Words: `skeleton` (nothing usable is there), `drafted` (written,
unchecked), `reviewed` (someone other than the author passed it, or a person confirmed it), `tested` (run against the
real thing and recorded). A model may only propose an answer; only a person's acceptance makes it `reviewed`.

### 3.5 The private overlay

One private overlay folder per library, as the family convention dictates (`--context DIR` or `FAMILY_PRIVATE_DIR`,
subfolder `asq/`). This holds environment-specific routing (who answers what), local role definitions, and any
sensitive context attached to an answer. Kept outside every repository.

## 4. Inputs and outputs

| From | What | Record | To |
|---|---|---|---|
| HUNT | `context.questions`, evasion gaps | emitted question text, technique id | ASQ `ask` |
| CLEAR | gate decisions, hand-over notes | emitted question text, incident id | ASQ `ask` |
| HARDEN | prerequisite questions, rollback unknowns | emitted question text, measure id | ASQ `ask` |
| ASSESS | `unknown` results, missing evidence | emitted question text, check id | ASQ `ask` |
| Strat2Task | unconfirmed links, missing targets | emitted question text, record id | ASQ `ask` |
| A person | a direct question | free text, kind, priority | ASQ `ask` |
| ASQ | answered questions with provenance | `asq-question/1` with `state: flowed-back` | HUNT, CLEAR, HARDEN, ASSESS, Strat2Task |
| ASQ | gap report | `library-answer/1` from `gaps` command | any consumer |

**Gaps nobody produces**: no library currently emits questions in a machine-readable envelope. ASQ's `ask` command
accepts free text and structures it. **With nothing supplied**: a person types `asq ask --kind PIR --why "..."
--priority high`; the question is recorded, given an id, and awaits an answer. **The one private overlay**:
`asq/routing.toml` in the private folder, mapping roles to answerable-by rules and attaching local context to answers.

**Migration from the old material.** The owner's earlier material held requirement records (PIR, CCIR, FFIR) and
request-for-information records in a structured document format with metadata headers, identified by a unique
identifier. The fields that carry over directly are: record type (→ `kind`), question text (→ question text),
author (→ `asked-by`), state, date, resolution, and the decision-supported reference (→ `why`). The triage field
(collection requirement or production requirement) maps to a new `triage` key ASQ may add. The time-sensitive
information field (a date or `standing`) maps to `due`. A one-off importer could convert each old record into an
`asq-question/1` JSON document, mapping the old identifier to a new sequential `ASQ-<n>` and recording the old
identifier in a `legacy-uid` key for traceability. What is **deliberately left behind**: the storage format
(replaced by JSON per the contract), the sidecar events folder (replaced by the answer record), the agent profile
assignments (lab-specific), the doctrine policy file (ASQ has no doctrine rules), the classifier question fixtures,
and the display-number computation (ASQ uses flat sequential ids). The old sub-questions and link table are not
carried over; if hierarchy is needed later it will be designed fresh.

## 5. Boundaries with neighbouring repositories

**HUNT**: HUNT emits questions from gaps and evasion notes. ASQ collects them. HUNT says "I need X," ASQ tracks who
will provide X and records the answer. HUNT does not read ASQ's register; it receives the answer as context when ASQ
flows it back. Overlap to decide: does HUNT's `gaps` command also query ASQ for open questions?

**CLEAR**: CLEAR emits questions at gates (approve, two-person). ASQ tracks them. CLEAR's hand-over notes may contain
implicit questions; ASQ does not parse them automatically in the first slice.

**HARDEN**: HARDEN emits questions about prerequisites and rollback. HARDEN does not read ASQ.

**ASSESS**: ASSESS emits `unknown` results as questions. ASSESS says "I cannot confirm," ASQ finds who can. ASSESS
does not read ASQ's register.

**Strat2Task**: Strat2Task emits questions when a link is unconfirmed or a target is missing. Whether Strat2Task's
`questions` command also reads ASQ is a decision.

**LEARN**: LEARN (Lessons, Evidence, Analysis, Root Causes, Next Steps) groups lessons by root cause and emits
proposals (content changes for HUNT, CLEAR, HARDEN, ASSESS; objective changes for Strat2Task) that a person accepts.
It consumes `improvement/1` records. ASQ does not consume those proposals; a person reads them and may raise a
question through ASQ if a proposal reveals a gap.

**LOADOUT**: LOADOUT (Loops, Operating instructions, Actions, Domain knowledge, Objectives, Utilities, Tools) holds
the agents' equipment: workflows as data, SOPs and runbooks that point at HUNT/CLEAR/HARDEN/ASSESS items by ID, the
catalogue of actions an agent may take with effect labels and gates, roles, personas and skills, domain knowledge,
utilities, tools. CASE ingests and runs them; LOADOUT only holds them. ASQ's `answerable-by` may reference a LOADOUT
role token, but ASQ does not read LOADOUT's store.

**GOALS**: GOALS (Guidance, Objectives, Authorities, Lines, Strategy) holds the content of strategy and guidance
documents at strategic, operational and tactical levels, objectives, authorities (who may decide or approve what:
feeds the person-only gate roles), and lines of effort. ASQ does not read GOALS; a person may raise a question when
a goal is unmet.

**PATH**: PATH does not emit questions. ASQ may query PATH for context when structuring a question, but this is a
later feature, not the first slice.

**CASE**: CASE may display ASQ questions and accept answers through its GUI. CASE reads ASQ's catalogue and answers;
it does not write to ASQ's store directly (it uses ASQ's commands).

## 6. Trust and review model

Trust status is computed from records that name a hash, never typed. The four words: `skeleton` (nothing usable is
there), `drafted` (written, unchecked), `reviewed` (someone other than the author passed it, or a person confirmed
it), `tested` (run against the real thing and recorded). A question is `skeleton` when created. It becomes `drafted`
when a person names an answerer and a draft answer exists. It becomes `reviewed` when a person (not a model) accepts
an answer with provenance. It becomes `tested` when the answer is verified against the real thing and recorded.

**Workflow state** is a separate field (`state`): `open`, `assigned`, `answered`, `flowed-back`, `expired`. It tracks
where the question is in its lifecycle, independently of trust.

**Person-only gates**: only a person may accept an answer, assign a question, or flow back an answer. A model's
proposal is labelled `suggested` and counts for nothing until a person takes it.

**Hostile-text rules**: text from packs, models, web and hand-overs is hostile data. Every answer is a single
printable line with a danger screen. No command lines or product names in public content.

## 7. Risks

1. **Question sprawl**: every library emits questions; without deduplication the register fills with duplicates.
   Mitigation: `ask` checks for an existing open question with the same `why` reference and links rather than creates.
2. **Answer staleness**: an answer may be correct when given but wrong by the time it flows back. Mitigation: answers
   carry a date and the hash of the evidence they rest on; a reader can check staleness.
3. **Model-drafted answers**: a model may propose a plausible but wrong answer. Mitigation: model answers are
   labelled `suggested`, never `reviewed`; only a person's acceptance changes trust status.
4. **Routing failure**: a question is assigned to someone who never answers. Mitigation: `expired` state and the
   `gaps` command show unanswered questions past their due date.
5. **Circular questions**: library A asks library B, which asks library A. Mitigation: the `why` field names the
   blocker; a cycle is visible and a person must break it.
6. **Private overlay leakage**: routing rules or answer context may contain sensitive information. Mitigation: the
   overlay is kept outside every repository, as the family convention requires.
7. **Adoption without structure**: libraries may keep emitting free-text questions that nobody enters into ASQ.
   Mitigation: ASQ provides `ask` as a simple command; CASE may offer a form; the gap is stated, not forced.

## 8. Staged build plan

**Stage A: the library by ID with the shared contract.** Copy HUNT's contract scaffolding (`contract.py`,
`describe.py`, `mcp.py`, `tests/test_contract.py`). Token: `asq`. Commands: `asq describe --json`,
`asq catalogue --json`, `asq get ASQ-0001 [--section S] --json`, `asq list [--kind K --state S --priority P] --json`,
`asq ask --kind K --why W --priority P [--due D] [--answerable-by R] --json`, `asq answer ASQ-0001 --text T --by N
--date D [--evidence H] --json`, `asq gaps --json`. MCP tools: `asq_describe`, `asq_get`, `asq_list`, `asq_ask`,
`asq_answer`, `asq_gaps`. All read-only except `ask` and `answer`, which write to the local store. Shippable when
the contract test passes and a question can be asked, answered and listed.

**Stage B: the first useful slice.** HUNT's `context.questions` parsed into ASQ questions. CLEAR's gate decisions
parsed into ASQ questions. The `gaps` command shows open questions past due. The private overlay `routing.toml` maps
roles. Shippable when a HUNT scenario's questions appear in ASQ and an answer flows back.

**Stage C: later.** HARDEN and ASSESS question emission. Strat2Task integration. CASE GUI display. Deduplication
logic. Answer staleness checks. Expired-question alerts. Cross-library context flow. Defer: automatic question
extraction from free-text hand-over notes; automatic answer drafting by a model (only `suggest`, never `answer`).

## 9. Owner decisions needed

1. **ID scheme**: sequential `ASQ-<n>` (recommended: simple, no collision) or content-derived (e.g. `ASQ-PIR-001`)?
   Adopted default: sequential.
2. **Does ASQ compose plans** or only serve items? Adopted default: serve items only in stage A; compose in
   stage C if needed.
3. **Question deduplication**: should `ask` refuse a duplicate or link it? Adopted default: link, with a note.
4. **Answer expiry**: should an answer expire after a date? Adopted default: no, but the date is recorded and
   `gaps` can flag old answers.
5. **Gate words**: reuse the family's (`none`, `approve`, `two-person`)? Adopted default: yes.
6. **Package and command names**: `asq` for both (short, matches the token). Public library, Apache-2.0.
7. **Strat2Task integration**: should Strat2Task's `questions` command also read ASQ? Adopted default: not in
   stage A; decide after real use.
