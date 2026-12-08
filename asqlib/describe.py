"""What ASQ emits, as library-describe/1: its schemas, commands, tools and words. It reads no data folder (Q22), so it is
public and the same wherever it is asked.

Only the commands that are built are listed: the contract test runs every example. `tools` lists the five tools of the
read-only MCP server (design 10.2).
"""

from . import __version__, contract
from .answer import SECTIONS
from .model import (ANSWER_STATUSES, CONFIDENCES, CONTRACT, GATES, KINDS_OF_QUESTION, LIBRARIES, LIST_CAP, PRIORITIES, ROWS_CAP,
                    STANDINGS, STATES, TEXT_CAP, TOKEN, TRIAGES)

STATUS = (
    ("skeleton", "none", "a question with no current answer: nothing beyond the record it was made from"),
    ("drafted", "draft", "a person or a model wrote content beyond the source record; nobody else has confirmed it"),
    ("reviewed", "checked", "a person other than the author confirmed it, in an authenticated record from the host"),
    ("tested", "proven", "run against the real thing and recorded in an authenticated record from the host"),
)

SCHEMAS = {
    contract.CATALOGUE: {"private": True, "hash": {"field": "content_sha256", "without": ["content_sha256", "taken"]}},
    contract.DESCRIBE: {"private": False, "hash": None},
    # "private" here is of the schema; each answer says its own
    contract.ANSWER: {"private": False, "hash": None, "maps": ["trust.status", "data.items[].status"]},
    "asq-question/1": {"private": True, "form": "json", "hash": None},
    "asq-assignment/1": {"private": True, "form": "json", "hash": None},
    "asq-answer/1": {"private": True, "form": "json", "hash": None},
    "asq-decision/1": {"private": True, "form": "json", "hash": None},
    "asq-ask/1": {"private": True, "form": "toml or json", "hash": None},
    "asq-context/1": {"private": True, "form": "json", "hash": None},
}

COMMANDS = (
    {"name": "describe", "emits": contract.DESCRIBE, "arguments": [], "action_effect": "read-only",
     "example": ["describe", "--json"]},
    {"name": "catalogue", "emits": contract.CATALOGUE, "arguments": [], "action_effect": "read-only",
     "example": ["catalogue", "--json"]},
    {"name": "get", "emits": contract.ANSWER, "arguments": ["id", "section", "as-of", "catalogue"],
     "action_effect": "read-only", "example": ["get", "ASQ-0004", "--json"], "unknown": ["get", "ASQ-9999", "--json"]},
    {"name": "list", "emits": contract.ANSWER,
     "arguments": ["kind", "state", "priority", "for-library", "answerable-by", "query", "limit", "as-of", "catalogue"],
     "action_effect": "read-only", "example": ["list", "--state", "answered", "--json"]},
    {"name": "gaps", "emits": contract.ANSWER, "arguments": ["limit", "as-of", "catalogue"], "action_effect": "read-only",
     "example": ["gaps", "--as-of", "2026-12-01", "--json"]},
    {"name": "check", "emits": contract.ANSWER, "arguments": ["as-of", "catalogue"], "action_effect": "read-only",
     "example": ["check", "--json"]},
    {"name": "export", "emits": contract.ANSWER, "arguments": ["for", "as-of", "document"], "action_effect": "read-only",
     "example": ["export", "--for", "hunt", "--as-of", "2026-12-01", "--json"]},
    {"name": "scenarios", "emits": contract.ANSWER, "arguments": [], "action_effect": "read-only",
     "example": ["scenarios", "--json"]},
    # without --data these write nothing: they say what they would do (the example reads the shipped examples)
    {"name": "ask", "emits": contract.ANSWER,
     "arguments": ["kind", "text", "why", "priority", "due", "answerable-by", "asked-by", "blocks", "triage", "replaces",
                   "catalogue", "date"],
     "action_effect": "changes",
     "example": ["ask", "--kind", "RFI", "--text", "Which hosts run the scheduler?", "--why", "Blocks the scheduled task plan.",
                 "--asked-by", "hunt", "--date", "2026-01-02", "--json"]},
    {"name": "collect", "emits": contract.ANSWER, "arguments": ["files", "catalogue", "date"], "action_effect": "changes",
     "example": ["collect", "--date", "2026-01-02", "--json"]},
    {"name": "assign", "emits": contract.ANSWER, "arguments": ["id", "to", "by", "date", "due"], "action_effect": "changes",
     "example": ["assign", "ASQ-0001", "--to", "intel-desk", "--by", "A. Lead", "--date", "2026-01-02", "--json"]},
    {"name": "answer", "emits": contract.ANSWER,
     "arguments": ["id", "text", "by", "date", "evidence", "confidence", "by-model"], "action_effect": "changes",
     "example": ["answer", "ASQ-0001", "--text", "Two sites run it.", "--by", "A. Analyst", "--date", "2026-01-02",
                 "--json"]},
    # a decision is a claim written in a file: `accepted-stated` / `rejected-stated`; no MCP tool writes one
    {"name": "accept", "emits": contract.ANSWER, "arguments": ["id", "by", "date", "reason", "answer"],
     "action_effect": "changes",
     "example": ["accept", "ASQ-0002", "--by", "B. Reviewer", "--date", "2026-03-12", "--json"]},
    {"name": "reject", "emits": contract.ANSWER, "arguments": ["id", "by", "date", "reason", "answer"],
     "action_effect": "changes",
     "example": ["reject", "ASQ-0002", "--by", "B. Reviewer", "--date", "2026-03-12", "--reason", "The wording is unclear.",
                 "--json"]},
)

# the MCP server's tools, each with the command it answers as (a find is a list with a query)
TOOLS = (("describe", "describe"), ("find", "list"), ("gaps", "gaps"), ("get", "get"), ("list", "list"))


def build():
    return {
        "schema": contract.DESCRIBE, "contract": CONTRACT,
        "library": TOKEN, "version": __version__, "title": "Analytical structured questions: records, answers and decisions",
        "schemas": {name: dict(rule) for name, rule in SCHEMAS.items()},
        "commands": [dict(command) for command in COMMANDS],
        "tools": [{"name": f"{TOKEN}_{name}", "command": command} for name, command in TOOLS],
        "vocab": {
            "status": [{"word": word, "tier": tier, "means": means} for word, tier, means in STATUS],
            "status_scope": None,
            "states": list(STATES),
            "standings": list(STANDINGS),
            "answer_status": list(ANSWER_STATUSES),
            "sections": {kind: list(names) for kind, names in SECTIONS.items()},
            "kinds": ["question", "assignment", "answer", "decision"],
            "question_kinds": [*KINDS_OF_QUESTION, "other"],
            # `changes` writes a record under --data; nothing changes a system
            "action_effect": ["read-only", "changes"],
            "gates": list(GATES),
            "priority": list(PRIORITIES),
            "triage": list(TRIAGES),
            "confidence": list(CONFIDENCES),
            "libraries": list(LIBRARIES),
        },
        "common_arguments": ["json", "data", "context"],
        "private_inputs": ["--data", "--context", "FAMILY_PRIVATE_DIR"],
        # the private overlay: only its asq/ folder is read, only to add caution; an answer that read it is private
        "overlay": {"folder": "asq", "files": ["asq/catalogues/<token>.json", "asq/routing.toml", "asq/deciders.toml"],
                    "adds": "caution only: a snapshot to compare with, a routing note, a list of who may be named in --by",
                    "private": True},
        "exit": {"0": "done", "1": "refused or a failed check", "2": "input it does not know or cannot read",
                 "3": "served, incomplete"},
        "limits": {"text": TEXT_CAP, "list": LIST_CAP, "rows": ROWS_CAP, "mcp_text": 60_000, "files_per_collect": 100,
                   "rows_per_collect": 1000, "gap_notes": 20, "blocks": 20, "evidence": 20, "snapshot_items": 20_000,
                   "record_bytes": 1 << 20, "deciders": 200},
    }
