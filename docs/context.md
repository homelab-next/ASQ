# ASQ: the private overlay

ASQ reads one private folder besides the data folder: `--context DIR`, else the folder the environment variable
`FAMILY_PRIVATE_DIR` names (the argument wins). Only its `asq/` subfolder is read, and only three things in it:

| File | What it holds | Effect |
|---|---|---|
| `asq/catalogues/<token>.json` | one library's `catalogue --json` output (`library-catalogue/1`), named by the library's token (`hunt.json`) | a snapshot to compare checked questions with, for a library the command line gave none for. A snapshot given with `--catalogue` for the same library wins, usable or not. |
| `asq/routing.toml` | `[routing]` then `PIR = "intel-desk"` (a kind and the role that answers it) | `assign` of a question of that kind to another role adds a note. Never a refusal; it fills nothing. |
| `asq/deciders.toml` | `deciders = ["B. Reviewer", "C. Reviewer"]` | when the file is there, `--by` of `accept` and `reject` must be one of the names (compared by the one-line reading, case folded); any other is refused (exit 1) and nothing is written. Where the file is not there, anyone may be named, with the note that a name is only a claim. |

## What the overlay cannot do (Q24)

- It cannot lower a gate or remove a requirement: nothing in it sets a state, a trust word or a gate. A list of deciders only
  refuses names; a name on it is still `accepted-stated`, a claim written in a file, never an authenticated decision.
- It cannot make anything accepted: a file that holds `state = "accepted"` or any other key changes nothing (those keys are never
  read).
- It cannot make a stale question fresh: a snapshot is more to compare with, and the command line's snapshot wins.
- It is never in a public output: an answer that read it says `private: true`. `describe` reads no folder at all (Q22) and is the
  same wherever it is asked. `export` never writes into it.

## Hostile files

The overlay is read as hostile data, like every input: the `asq/` folder, the `catalogues/` folder and every file in them are read
only when they are real (a link is never followed); `<token>.json` names must be a plain token (`[a-z][a-z0-9]{1,15}`), anything
else is left out with a note, and a snapshot of another library than its name says is not used; at most 100 files are read (a cut
is counted); `deciders.toml` and `routing.toml` are read to 64 KiB, as TOML, at most 200 names or rows (a cut is counted), each
one printable line; what is wrong is a note that names the file inside `asq/` and never a path of the machine.

The MCP server reads the overlay from its own environment only (`FAMILY_PRIVATE_DIR`): no tool argument names a folder.
