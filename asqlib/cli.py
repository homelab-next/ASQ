"""The asq command: describe the library, list what it holds, get one record or one part of it, list the gaps, write the
catalogue, store questions (ask, collect), assign them, record answers, write a person's stated decision on an answer (accept,
reject) and print the `asq-context/1` hand-back (export).

With --json a command prints one library-answer/1 (or the catalogue or describe document) and nothing else; a command line
that cannot be read is then answered with the error unknown-argument. Without --json it prints a text form. Only ask, collect,
assign, answer, accept and reject write, and only their own records under --data; nothing is run or fetched. Without --data a
writing command is a dry run over the shipped invented examples.

Exit 0 done; 3 served with something left out or odd; 1 refused or a failed check; 2 input it does not know or cannot read.
"""

import argparse
import os
import sys
import traceback

from . import act, catalogue, checkcmd, context, contract, describe, export, intake, serve, snapshot, store
from .canon import dumps
from .model import TOKEN

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "examples")
COMMANDS = ("describe", "catalogue", "get", "list", "gaps", "check", "export", "scenarios", "ask", "collect", "assign", "answer",
            "accept", "reject")
WRITES = ("ask", "collect", "assign", "answer", "accept", "reject")


class Unreadable(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def __init__(self, **kw):
        super().__init__(allow_abbrev=False, **kw)

    def error(self, message):
        raise Unreadable(message)


def parser():
    top = Parser(prog=TOKEN, description="Analytical structured questions: records only; nothing here acts.")
    common = Parser(add_help=False)
    common.add_argument("--json", action="store_true", help="print the library-answer/1 document")
    common.add_argument("--data", help="a data folder of stored records; without it the invented examples are read")
    common.add_argument("--context", help="the private folder; only its asq/ folder is read (else FAMILY_PRIVATE_DIR)")
    snaps = Parser(add_help=False)
    snaps.add_argument("--catalogue", action="append", default=[], metavar="FILE",
                       help="one library's catalogue --json output (library-catalogue/1); repeatable")
    asof = Parser(add_help=False)
    asof.add_argument("--as-of", help="YYYY-MM-DD: a question due before it with no accepted-stated answer is expired")
    sub = top.add_subparsers(dest="command", parser_class=Parser, required=True)
    sub.add_parser("describe", parents=[common], help="what the library emits")
    sub.add_parser("catalogue", parents=[common], help="the records as a library-catalogue/1 document")
    one = sub.add_parser("get", parents=[common, snaps, asof], help="one record, or one section of it")
    one.add_argument("id")
    one.add_argument("--section")
    many = sub.add_parser("list", parents=[common, snaps, asof], help="questions")
    many.add_argument("--kind")
    many.add_argument("--state")
    many.add_argument("--priority")
    many.add_argument("--for-library", dest="for_library")
    many.add_argument("--answerable-by", dest="answerable_by")
    many.add_argument("--query")
    many.add_argument("--limit")
    gap = sub.add_parser("gaps", parents=[common, snaps, asof], help="questions with no answer, and questions past their due")
    gap.add_argument("--limit")
    sub.add_parser("check", parents=[common, snaps, asof], help="the independent checker over a data folder")
    out = sub.add_parser("export", parents=[common, asof], help="the asq-context/1 document of one library's answered questions")
    out.add_argument("--for", dest="for_token", required=True, metavar="TOKEN")
    out.add_argument("--document", action="store_true", help="print the asq-context/1 document alone")
    only = Parser(add_help=False)
    only.add_argument("--json", action="store_true", help="print the library-answer/1 document")
    sub.add_parser("scenarios", parents=[only], help="run the invented end-to-end scenarios")
    ask = sub.add_parser("ask", parents=[common, snaps], help="store one question from arguments (needs --data)")
    for name in ("kind", "text", "why", "priority", "due", "answerable-by", "asked-by", "triage", "replaces"):
        ask.add_argument(f"--{name}", dest=name.replace("-", "_"))
    ask.add_argument("--blocks", action="append", default=[], metavar="TOKEN:ID", help="what this blocks; repeatable")
    ask.add_argument("--date", required=True, help="YYYY-MM-DD: nothing here reads a clock")
    col = sub.add_parser("collect", parents=[common, snaps], help="store asq-ask/1 hand-off files as questions (needs --data)")
    col.add_argument("files", nargs="*", metavar="FILE")
    col.add_argument("--date", required=True, help="YYYY-MM-DD: nothing here reads a clock")
    asg = sub.add_parser("assign", parents=[common], help="write who is asked to answer a question (needs --data)")
    asg.add_argument("id")
    asg.add_argument("--to", required=True)
    asg.add_argument("--by", required=True)
    asg.add_argument("--date", required=True)
    asg.add_argument("--due")
    ans = sub.add_parser("answer", parents=[common], help="write an answer to a question (needs --data)")
    ans.add_argument("id")
    ans.add_argument("--text", required=True)
    ans.add_argument("--by", required=True)
    ans.add_argument("--date", required=True)
    ans.add_argument("--evidence", action="append", default=[], help="a sha256 or a locator, no path or URL; repeatable")
    ans.add_argument("--confidence")
    ans.add_argument("--by-model", action="store_true", dest="by_model", help="a model drafted this: always suggested")
    for word in ("accept", "reject"):
        dec = sub.add_parser(word, parents=[common], help=f"write a stated {word} decision on an answer (needs --data)")
        dec.add_argument("id")
        dec.add_argument("--by", required=True, help="who decides: a typed name proves nothing, so it is only stated")
        dec.add_argument("--date", required=True, help="YYYY-MM-DD: nothing here reads a clock")
        dec.add_argument("--answer", help="the answer (ANS-NNNN); else the latest current answer")
        dec.add_argument("--reason", required=word == "reject", help="why")
    return top


def _limit(value):
    if value is None:
        return None
    return int(value) if value.isascii() and value.isdigit() else value


def text_of(document):
    """An answer as the text form: the status line first, then the notes, then what it says."""
    data = document["data"]
    head = document["trust"]["line"] if document.get("trust") else "status: none"
    out = [head] + [f"note: {note}" for note in document["notes"]]
    if "text" in data:
        out.append(data["text"])
    elif "items" in data and document["command"] == "gaps":
        out += [f"{row['type']}  {row['id']}  {row['state']}  {row['title']}" for row in data["items"]]
        out.append(f"total: {data['total']}" + (f", {data['more']} more not shown" if data["more"] else ""))
    elif "items" in data:
        out += [f"{row['id']}  {row['kind']}  {row['state']}  {row['status']}  {row['title']}" for row in data["items"]]
        out.append(f"total: {data['total']}" + (f", {data['more']} more not shown" if data["more"] else ""))
    elif "context" in data:
        out += [f"{row['id']}  {row['answer_status']}  {row['answer']}" for row in data["context"]["questions"]]
        out.append(f"total: {data['total']}" + (f", {data['more']} more not shown" if data["more"] else ""))
    return "\n".join(out) + "\n"


def _emit(out):
    sys.stdout.flush()
    sys.stdout.buffer.write(out.encode("utf-8"))
    sys.stdout.buffer.flush()


def _fail(command, code, message, as_json, private=False, nearest=()):
    document = contract.failure(command, code, message, nearest=nearest, private=private)
    if as_json:
        _emit(dumps(document))
    else:
        print(f"asq: {message}", file=sys.stderr)
    return contract.exit_of(document)


def _print(document, as_json):
    if as_json:
        _emit(dumps(document))
    elif document["ok"]:
        _emit(text_of(document))
    else:
        for said in [document["error"]["message"], *document["error"].get("problems", [])]:
            print(f"asq: {said}", file=sys.stderr)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    as_json = "--json" in argv
    try:
        args = parser().parse_args(argv)
    except Unreadable:
        # the message repeats no value the caller typed
        made_out = next((word for word in argv if word in COMMANDS), "unknown")
        return _fail(made_out, "unknown-argument", "the command line cannot be read: see asq --help", as_json)
    except SystemExit as stop:      # --help
        return stop.code or 0
    command, as_json = args.command, args.json
    try:
        if command == "describe":
            _emit(dumps(describe.build()) if as_json else _describe_text(describe.build()))
            return 0
        if command == "scenarios":
            from . import scenarios
            document, code = scenarios.answer(scenarios.run_all())
            _print(document, as_json)
            return code
        overlay = context.load(context.resolve(args.context, os.environ))
        private = args.data is not None or overlay.used
        as_of = getattr(args, "as_of", None)
        try:
            serve.check_date(as_of)
        except serve.Refusal as refusal:
            return _fail(command, refusal.code, str(refusal), as_json, private)
        try:
            library = serve.Library(args.data if args.data is not None else DATA, private, as_of)
        except store.DataFolderError as error:
            return _fail(command, "bad-input", str(error), as_json, private)
        extra = list(overlay.notes)
        if command == "catalogue":
            document, incomplete = catalogue.build(library)
            _emit(dumps(document) if as_json else "".join(f"{row['id']}  {row['kind']}  {row['status']}  {row['title']}\n"
                                                          for row in document["items"]))
            for note in library.folder_notes() + extra:
                print(f"asq: note: {note}", file=sys.stderr)
            return 3 if incomplete or overlay.problem else 0
        if command == "check":
            document, code = checkcmd.run(args.data if args.data is not None else DATA,
                                          args.catalogue + overlay.paths_not_in(snapshot.load(args.catalogue)), as_of, private)
            if document["ok"]:
                contract.add_notes(document, extra)
                code = 3 if code == 0 and overlay.problem else code
            _print(document, as_json)
            return code
        snaps = snapshot.load(getattr(args, "catalogue", []) or [])
        overlay.add_snapshots(snaps)
        if command in WRITES or command == "export":
            if command == "ask":
                row = {k: v for k, v in (("kind", args.kind), ("text", args.text), ("why", args.why),
                                         ("priority", args.priority), ("due", args.due),
                                         ("answerable-by", args.answerable_by), ("asked-by", args.asked_by),
                                         ("triage", args.triage)) if v is not None}
                if args.blocks:
                    row["blocks"] = list(args.blocks)
                document, code = intake.run_ask(library, args.data, row, args.date, snaps, args.replaces)
            elif command == "collect":
                document, code = intake.run_collect(library, args.data, args.files, args.date, snaps)
            elif command == "assign":
                document, code = act.run_assign(library, args.data, args.id, args.to, args.by, args.date, args.due, overlay)
            elif command == "answer":
                document, code = act.run_answer(library, args.data, args.id, args.text, args.by, args.date, args.evidence,
                                                args.confidence, args.by_model)
            elif command == "export":
                document, code = export.run(library, args.for_token)
                if document["ok"]:
                    contract.add_notes(document, extra)
                    code = 3 if code == 0 and overlay.problem else code
                    if args.document:
                        _emit(dumps(document["data"]["context"]))
                        for note in document["notes"]:
                            print(f"asq: note: {note}", file=sys.stderr)
                        return code
                _print(document, as_json)
                return code
            else:
                document, code = act.run_decide(library, args.data, command, args.id, args.by, args.date, args.reason,
                                                args.answer, overlay)
            if document["ok"]:
                contract.add_notes(document, extra)
                code = 3 if code == 0 and overlay.problem else code
            _print(document, as_json)
            return code
        arguments = {"id": getattr(args, "id", None), "section": getattr(args, "section", None),
                     "kind": getattr(args, "kind", None), "state": getattr(args, "state", None),
                     "priority": getattr(args, "priority", None), "for_library": getattr(args, "for_library", None),
                     "answerable_by": getattr(args, "answerable_by", None), "query": getattr(args, "query", None),
                     "limit": _limit(getattr(args, "limit", None))}
        document, code = serve.run(library, command, snaps=snaps, **arguments)
        if document["ok"]:
            contract.add_notes(document, extra)
            code = 3 if code == 0 and overlay.problem else code
        _print(document, as_json)
        return code
    except BrokenPipeError:
        return 0
    except Exception:
        # whatever it is, no traceback reaches standard output: the detail is on standard error only
        traceback.print_exc(file=sys.stderr)
        return _fail(command, "internal", "an internal fault; the detail is on standard error", as_json)


def _describe_text(found):
    lines = [f"{found['library']} {found['version']}: {found['title']}", "commands:"]
    lines += [f"  {' '.join(command['example'])}" for command in found["commands"]]
    return "\n".join(lines) + "\n"
