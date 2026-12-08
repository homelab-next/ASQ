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

1. **What a question's hash is.** 1.1 says `content_hash` is over "the question's fields", 1.2 and 1.3 that `question_sha256`
   is over "the question's canonical JSON". Read: both are one value, the hash over every key the schema defines except
   `content_hash`. A hash over the original fourteen fields only (before 2.7 added three) is accepted with a note. An
   answer bound to either that value or the hash of the whole record is current.
2. **Answer hash.** Over the keys the answer schema defines; an unknown key changes nothing and is a note.
3. **Which fields may be missing.** The design lists all fields, but "nothing required or refused". Missing `text`, `why`,
   `asked-by` (null or empty, with their gap note) are not problems. Missing `kind`, `priority`, `blocks`, `due`, `replaces`,
   `created`, `content_hash`, `answerable-by` is a problem; missing `defaults`, `gap_notes`, `triage` or the three 2.7
   fields is a note.
4. **Unknown vocabulary words.** Kind: the design says kept as `other`, so a stored unknown kind is a problem. Priority,
   confidence and triage: no rule, so a note. A decision word outside accept/reject is a problem.
5. **`accept` and its reason.** 1.4 says `reason` is null for accept, 4.1 lets `asq accept` take `--reason`. A reason on an
   accept is a note; reject without a reason is a problem.
6. **Model answers.** 1.3 says `by_model` answers are "always suggested"; 5.1 and Q44 let a person's accepting decision
   make one accepted-stated. Read: after such a decision either mark is accepted for it; with none, `stated` is a problem.
7. **Several answers on one question** and which one an export shows: silent. An entry must equal some stored answer of
   the question; `stated` only if that answer's decision stands and the question is accepted-stated.
8. **"Stale answer" in the state table.** Read as: an answer bound to an old hash counts for nothing in every row
   (answered, rejected-stated, accepted-stated), as 5.1 says in its last paragraph.
9. **A decision on a superseded question** counts for nothing and gives no note: the table says so, it is not a fault.
10. **Dates in a rival decision** that are not dates sort first (lowest); the DEC number then decides.
11. **Assignments.** A stale assignment (hash differs) is a note; an assignment of any hash still makes `assigned`.
12. **Blocks with several entries.** `blocks_checked` and `item_sha256` are single. Read: checked means a catalogue object
    and an item sha of one of the entries of the catalogue's library; an entry of another library is a note.
13. **Same snapshot, different item.** When the supplied snapshot has the same `content_sha256` the question names and the
    item is missing or differs, that contradicts Q40 and is a problem; a later snapshot gives a stale note (2.7).
14. **No snapshot on a read.** A note per folder (Q42), so a folder with a checked question exits 3 without `--catalogue`.
15. **Duplicates (2.5/Q06) with no text.** Two questions with no text and one kind are a note, not a duplicate: "text not
    stated" is not content.
16. **`--as-of` in `check_answer`.** With none given, a shown state needs a note that expiry was not checked, and a shown
    `expired` is accepted when the question has a date due (the checker cannot know the date).
17. **Tab and newline.** A stored tab or newline is a problem (family ruling); text not equal to its one-line reading is a
    note, because the design says "folded before display", not before storing.
18. **Paths in text.** A record's text may mention a path (it is data the danger screen reads); in an output only a machine
    path (home, temporary, data folder, working folder) or a prefix such as `/home/` is a problem.
19. **`asq-context/1` entries.** Missing questions that were asked by the library and have an answer are not a problem
    (silent on stale or superseded ones); a question not asked by that library is.
20. **Gaps in numbering** are kept by design (1.8): never reported.
21. **Q07 versus unknown keys.** `state`, `trust_status`, `stale` are problems at any depth; `reviewed` and `tested` as keys
    too (anti-goal: a data file claiming status). Any other extra key is a note.
