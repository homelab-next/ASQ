"""The read-only MCP server (task 5, design 9.2, invariant L24). Written before the server: it is skipped until
asqlib/mcp.py exists, and then it must pass. Run it with

    PYTHONDONTWRITEBYTECODE=1 python3 -m unittest tests.test_mcp -v

What the server is, as these tests hold it (design 9.2 and the shared contract, part 12):

* `python3 -m asqlib.mcp [--data DIR]` speaks JSON-RPC 2.0 over stdio, one message a line; stdout holds protocol and nothing
  else; the server answers every line it can and exits 0 when stdin closes. No input makes it crash.
* `initialize` (params.protocolVersion `2025-11-25`) is answered with result.protocolVersion `2025-11-25`,
  result.capabilities `{"tools": {}}` and result.serverInfo `{"name": "asq", "version": <asqlib.__version__>}`. A
  notification (no id) is never answered.
* `tools/list` answers result.tools: exactly the five tools below, sorted by name, each with `name`, a non-empty
  `description`, `inputSchema` (`type` object, `properties`, `additionalProperties` false, `required` naming the arguments
  that are needed) and `annotations` `{"readOnlyHint": true, "openWorldHint": false}`.
* `tools/call` with params `{name, arguments}` answers result `{content: [{type: "text", text}], structuredContent, isError}`.
  `structuredContent` is the very `library-answer/1` (or, for asq_describe, the `library-describe/1`) that the command
  line prints with --json for the same arguments over the same data folder: the same bytes once parsed. A folder that is
  odd is served (isError false, notes in the answer) as the command line serves it. `content[0].text` is a non-empty text
  whose first line is the answer's `trust.line`, or `status: none` where the answer has no trust.
* A refusal the command line would exit 1 or 2 on is a result with isError true and structuredContent the failure answer
  (`ok` false, `error.code`, `error.message`, `error.nearest`). An argument the tool does not have is `unknown-argument`; a
  missing argument, or one of the wrong type, is `bad-input`; an ID the library does not hold is `unknown-id` with the same
  `nearest` as the command line. A tool name that does not exist, and `arguments` that is not an object, are JSON-RPC errors
  with code -32602 (and the request's id); a line that is not JSON is the error -32700 with id null; a method that does not
  exist is an error with an integer code. The server goes on to the next line after each.
* Tool -> command line: asq_describe -> `describe`; asq_get {id, section} -> `get ID [--section S]`;
  asq_list {phase, library, state, limit} -> `list [--phase P] [--library L] [--state S] [--limit N]`;
  asq_find {query, limit} -> `list --query Q [--limit N]`; asq_gaps {} -> `gaps`. `--data` is the server's own flag,
  fixed at start; no tool takes a folder, a path, a context or a person's name, and none writes anything.
"""
import hashlib
import json
import os
import subprocess
import sys
import unittest

from .support import EXAMPLES, REPO, run, tmp, write

if not (REPO / "asqlib" / "mcp.py").is_file():
    raise unittest.SkipTest("asqlib.mcp not built")

from asqlib import __version__  # noqa: E402
from .records import answer, decision, put, question  # noqa: E402

TOOLS = ["asq_describe", "asq_find", "asq_gaps", "asq_get", "asq_list"]
ARGUMENTS = {"asq_describe": set(), "asq_find": {"query", "limit", "as_of"}, "asq_gaps": {"limit", "as_of"},
             "asq_get": {"id", "section", "as_of"},
             "asq_list": {"kind", "state", "priority", "for_library", "answerable_by", "limit", "as_of"}}
REQUIRED = {"asq_describe": [], "asq_find": ["query"], "asq_gaps": [], "asq_get": ["id"], "asq_list": []}
INIT = {"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {"protocolVersion": "2025-11-25"}}


def call(name, arguments=None, number=1):
    params = {"name": name} if arguments is None else {"name": name, "arguments": arguments}
    return {"jsonrpc": "2.0", "id": number, "method": "tools/call", "params": params}


def session(messages, data=None, env=None, cwd=None, init=True, raw=None):
    """(replies, stderr, exit code) of a fresh server given the messages, each one line, after an initialize."""
    sent = raw if raw is not None else "".join(json.dumps(m) + "\n" for m in ([INIT] if init else []) + list(messages)).encode()
    argv = [sys.executable, "-B", "-m", "asqlib.mcp"] + (["--data", str(data)] if data is not None else [])
    done = subprocess.run(argv, input=sent, capture_output=True, timeout=120, cwd=cwd or REPO,
                          env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": str(REPO), **(env or {})})
    lines = done.stdout.decode("utf-8").splitlines()
    return [json.loads(line) for line in lines], done.stderr.decode("utf-8"), done.returncode


def result(name, arguments=None, data=None):
    replies, _, _ = session([call(name, arguments)], data=data)
    return replies[1]["result"]


def cli(argv, data=None):
    code, out, _ = run([*argv, "--json", *(["--data", data] if data is not None else [])])
    return code, json.loads(out)


class Protocol(unittest.TestCase):
    def test_initialize_and_the_list_of_tools(self):
        replies, err, code = session([{"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}])
        self.assertEqual(code, 0, err)
        self.assertEqual(replies[0]["id"], 0)
        self.assertEqual(replies[0]["result"]["protocolVersion"], "2025-11-25")
        self.assertEqual(replies[0]["result"]["capabilities"], {"tools": {}})
        self.assertEqual(replies[0]["result"]["serverInfo"], {"name": "asq", "version": __version__})
        tools = replies[1]["result"]["tools"]
        self.assertEqual([t["name"] for t in tools], TOOLS)
        for tool in tools:
            self.assertEqual(tool["annotations"], {"readOnlyHint": True, "openWorldHint": False})
            self.assertTrue(tool["description"])
            schema = tool["inputSchema"]
            self.assertEqual(schema["type"], "object")
            self.assertIs(schema["additionalProperties"], False)
            self.assertEqual(set(schema["properties"]), ARGUMENTS[tool["name"]], tool["name"])
            self.assertEqual(schema.get("required", []), REQUIRED[tool["name"]])
        types = {n: tool["inputSchema"]["properties"] for n, tool in ((t["name"], t) for t in tools)}
        self.assertEqual(types["asq_list"]["limit"]["type"], "integer")
        self.assertEqual(types["asq_get"]["id"]["type"], "string")

    def test_the_tools_are_those_describe_names(self):
        replies, _, _ = session([{"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}])
        described = cli(["describe"])[1]
        self.assertEqual([t["name"] for t in described["tools"]], [t["name"] for t in replies[1]["result"]["tools"]])

    def test_no_tool_records_a_decision_or_takes_a_name(self):
        replies, _, _ = session([{"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}])
        banned = {"by", "name", "person", "user", "author", "principal", "date", "decision", "reason", "accept", "reject",
                  "verification_seen", "data", "dir", "path", "folder", "context", "file"}
        for tool in replies[1]["result"]["tools"]:
            self.assertFalse(banned & set(tool["inputSchema"]["properties"]), tool["name"])
            for word in ("accept", "reject", "decide", "intake", "propose", "analyse", "confirm", "approve", "review",
                         "answer", "record", "write", "delete"):
                self.assertNotIn(word, tool["name"])

    def test_a_notification_is_not_answered_and_a_line_that_is_not_json_is_an_error_and_the_server_goes_on(self):
        raw = (json.dumps(INIT) + "\n" + json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n"
               + "this is not json\n" + "\n" + json.dumps(call("asq_gaps", {}, 7)) + "\n").encode()
        replies, err, code = session([], raw=raw)
        self.assertEqual(code, 0, err)
        self.assertEqual(len(replies), 3, replies)
        self.assertEqual(replies[1]["error"]["code"], -32700)
        self.assertIsNone(replies[1]["id"])
        self.assertEqual(replies[2]["id"], 7)
        self.assertIs(replies[2]["result"]["isError"], False)
        self.assertNotIn("Traceback", err)

    def test_an_unknown_method_is_an_error_and_the_server_goes_on(self):
        replies, _, code = session([{"jsonrpc": "2.0", "id": 5, "method": "nosuch/method", "params": {}}, call("asq_gaps", {}, 6)])
        self.assertEqual(code, 0)
        self.assertEqual(replies[1]["id"], 5)
        self.assertIsInstance(replies[1]["error"]["code"], int)
        self.assertIs(replies[2]["result"]["isError"], False)

    def test_stdout_is_protocol_and_nothing_else_and_it_ends_when_stdin_closes(self):
        replies, err, code = session([call("asq_get", {"id": "ASQ-0001"}), call("asq_list", {}, 2)])
        self.assertEqual(code, 0, err)
        for reply in replies:
            self.assertEqual(reply["jsonrpc"], "2.0")

    def test_an_unknown_tool_and_arguments_that_are_not_an_object_are_invalid_params(self):
        replies, err, code = session([call("asq_accept", {"id": "ASQ-0001", "by": "X"}, 1),
                                      call("asq_get", ["ASQ-0001"], 2), call("x\ny", {}, 3), call("asq_gaps", {}, 4)])
        self.assertEqual(code, 0, err)
        for reply, number in zip(replies[1:4], (1, 2, 3)):
            self.assertEqual((reply["id"], reply["error"]["code"]), (number, -32602), reply)
            self.assertNotIn("result", reply)
        self.assertEqual(replies[3]["error"]["message"].count("\n"), 0)
        self.assertIs(replies[4]["result"]["isError"], False)


class Answers(unittest.TestCase):
    CASES = [("asq_describe", {}, ["describe"]),
             ("asq_get", {"id": "ASQ-0004"}, ["get", "ASQ-0004"]),
             ("asq_get", {"id": "ASQ-0002", "section": "why"}, ["get", "ASQ-0002", "--section", "why"]),
             ("asq_get", {"id": "DEC-0002"}, ["get", "DEC-0002"]),
             ("asq_get", {"id": "ASQ-0001", "as_of": "2026-12-01"}, ["get", "ASQ-0001", "--as-of", "2026-12-01"]),
             ("asq_list", {}, ["list"]),
             ("asq_list", {"state": "answered", "for_library": "hunt"}, ["list", "--state", "answered", "--for-library", "hunt"]),
             ("asq_list", {"kind": "RFI", "limit": 1}, ["list", "--kind", "RFI", "--limit", "1"]),
             ("asq_list", {"priority": "critical", "answerable_by": "identity-owner", "as_of": "2026-12-01"},
              ["list", "--priority", "critical", "--answerable-by", "identity-owner", "--as-of", "2026-12-01"]),
             ("asq_find", {"query": "weekends rota"}, ["list", "--query", "weekends rota"]),
             ("asq_find", {"query": "hunt", "limit": 2}, ["list", "--query", "hunt", "--limit", "2"]),
             ("asq_gaps", {}, ["gaps"]),
             ("asq_gaps", {"as_of": "2026-12-01"}, ["gaps", "--as-of", "2026-12-01"])]

    def test_each_tool_gives_the_answer_the_command_line_gives(self):
        calls = [call(name, arguments, n) for n, (name, arguments, _) in enumerate(self.CASES, 1)]
        replies, err, code = session(calls)
        self.assertEqual(code, 0, err)
        for reply, (name, arguments, argv) in zip(replies[1:], self.CASES):
            with self.subTest(name=name, arguments=arguments):
                got = reply["result"]
                self.assertIs(got["isError"], False)
                self.assertEqual(got["structuredContent"], cli(argv)[1])
                self.assertEqual(len(got["content"]), 1)
                self.assertEqual(got["content"][0]["type"], "text")
                first = got["content"][0]["text"].splitlines()[0]
                trust = got["structuredContent"].get("trust")
                self.assertEqual(first, trust["line"] if trust else "status: none")

    def test_find_is_a_list_with_a_query(self):
        got = result("asq_find", {"query": "weekends"})["structuredContent"]
        self.assertEqual((got["command"], got["ok"]), ("list", True))
        self.assertEqual([r["id"] for r in got["data"]["items"]], ["ASQ-0008"])
        self.assertEqual(got["data"]["items"][0]["matched"], ["weekends"])

    def test_a_cut_is_counted(self):
        got = result("asq_list", {"limit": 3})["structuredContent"]
        self.assertEqual((got["cut"], got["data"]["more"], len(got["data"]["items"])), (True, 6, 3))

    def test_the_same_data_folder_as_the_command_line_and_it_is_private(self):
        root = tmp(self)
        q = question(1)
        a = answer(1, q)
        put(root, q, question(2, text="Another?"), a, decision(1, a))
        for name, arguments, argv in (("asq_list", {}, ["list"]), ("asq_get", {"id": "ANS-0001"}, ["get", "ANS-0001"]),
                                      ("asq_gaps", {}, ["gaps"]), ("asq_get", {"id": "ASQ-0001"}, ["get", "ASQ-0001"])):
            got = result(name, arguments, data=root)
            self.assertEqual(got["structuredContent"], cli(argv, str(root))[1])
            self.assertIs(got["structuredContent"]["private"], True)
        self.assertEqual(result("asq_get", {"id": "ASQ-0001"})["structuredContent"]["private"], False)

    def test_an_odd_folder_is_served_with_its_notes_as_the_command_line_serves_it(self):
        root = tmp(self)
        put(root, question(1, state="accepted-stated"), question(2, text="Another?"))
        write(root, "questions/ASQ-0003.json", "{")
        write(root, "questions/ASQ-0002-copy.json", question(2))
        for name, arguments, argv in (("asq_list", {}, ["list"]), ("asq_get", {"id": "ASQ-0001"}, ["get", "ASQ-0001"]),
                                      ("asq_gaps", {}, ["gaps"])):
            got = result(name, arguments, data=root)
            self.assertIs(got["isError"], False)
            self.assertTrue(got["structuredContent"]["notes"])
            self.assertEqual(got["structuredContent"], cli(argv, str(root))[1])
            self.assertNotIn(str(root), json.dumps(got))

    def test_a_folder_that_cannot_be_read_is_an_error_result_not_a_crash(self):
        root = tmp(self)
        replies, err, code = session([call("asq_list", {}), call("asq_describe", {}, 2)], data=root / "nosuch")
        self.assertEqual(code, 0, err)
        self.assertIs(replies[1]["result"]["isError"], True)
        self.assertEqual(replies[1]["result"]["structuredContent"]["error"]["code"], "bad-input")
        self.assertNotIn(str(root), json.dumps(replies))
        self.assertIs(replies[2]["result"]["isError"], False)

    def test_describe_reads_no_data_folder(self):
        replies, _, _ = session([call("asq_describe", {})], data="/nonexistent-folder-for-the-test")
        self.assertEqual(replies[1]["result"]["structuredContent"], cli(["describe"])[1])


class Refusals(unittest.TestCase):
    def one(self, name, arguments):
        got = result(name, arguments)
        self.assertIs(got["isError"], True, got)
        found = got["structuredContent"]
        self.assertEqual((found["schema"], found["ok"], found["trust"]), ("library-answer/1", False, None))
        self.assertTrue(found["error"]["message"])
        self.assertNotIn("data", found)
        self.assertTrue(got["content"][0]["text"])
        self.assertNotIn("Traceback", json.dumps(got))
        return found

    def test_an_unknown_id_is_unknown_id_with_the_nearest_as_the_command_line_gives_them(self):
        found = self.one("asq_get", {"id": "ASQ-0011"})
        self.assertEqual(found, cli(["get", "ASQ-0011"])[1])
        self.assertEqual((found["error"]["code"], found["error"]["nearest"]), ("unknown-id", ["ASQ-0009", "ASQ-0008", "ASQ-0007"]))

    def test_an_unknown_section_and_a_state_that_is_not_one(self):
        self.assertEqual(self.one("asq_get", {"id": "ASQ-0001", "section": "nope"})["error"]["code"], "unknown-section")
        self.assertEqual(self.one("asq_list", {"state": "accepted"})["error"]["code"], "bad-input")

    def test_an_argument_the_tool_does_not_have_is_unknown_argument_never_a_person_a_folder_or_a_path(self):
        for name, arguments in (("asq_get", {"id": "ASQ-0001", "by": "X. Person"}),
                                ("asq_get", {"id": "ASQ-0001", "decision": "accept"}),
                                ("asq_list", {"data": "/tmp"}), ("asq_list", {"context": "/tmp"}),
                                ("asq_gaps", {"dir": "x"}), ("asq_describe", {"path": "x"}),
                                ("asq_find", {"query": "a", "name": "X"}), ("asq_get", {"id": "ASQ-0001", "date": "2026-01-01"}),
                                ("asq_list", {"reason": "x"}), ("asq_gaps", {"to": "x"})):
            with self.subTest(name=name, arguments=arguments):
                self.assertEqual(self.one(name, arguments)["error"]["code"], "unknown-argument")

    def test_a_missing_argument_or_one_of_the_wrong_type_is_bad_input(self):
        for name, arguments in (("asq_get", {}), ("asq_get", {"id": ""}), ("asq_get", {"id": 5}),
                                ("asq_get", {"id": "ASQ-0001", "section": 5}), ("asq_get", {"id": "ASQ-0001", "as_of": 5}), ("asq_gaps", {"as_of": "x"}),
                                ("asq_list", {"as_of": "2026-13-01"}), ("asq_list", {"state": "accepted"}), ("asq_get", {"id": "a b"}),
                                ("asq_find", {}), ("asq_find", {"query": ""}), ("asq_find", {"query": 5}),
                                ("asq_list", {"limit": "5"}), ("asq_list", {"limit": 0}), ("asq_list", {"limit": 201}),
                                ("asq_list", {"limit": True}), ("asq_list", {"limit": 1.5}), ("asq_list", {"kind": 3}),
                                ("asq_list", {"for_library": ["a"]}),
                                ("asq_find", {"query": "a", "limit": -1})):
            with self.subTest(name=name, arguments=arguments):
                self.assertEqual(self.one(name, arguments)["error"]["code"], "bad-input")

    def test_arguments_left_out_are_the_same_as_an_empty_object(self):
        replies, _, _ = session([call("asq_gaps", None, 1), call("asq_gaps", {}, 2)])
        self.assertEqual(replies[1]["result"]["structuredContent"], replies[2]["result"]["structuredContent"])

    def test_hostile_text_in_a_request_is_not_echoed_as_it_came(self):
        got = result("asq_get", {"id": "x‮\ny\x00"})
        self.assertIs(got["isError"], True)
        for text in (json.dumps(got, ensure_ascii=False), got["content"][0]["text"]):
            self.assertNotIn("‮", text)
            self.assertNotIn("\x00", text)


def tree(root):
    out = {}
    for base, folders, files in os.walk(root):
        for name in sorted(files):
            path = os.path.join(base, name)
            with open(path, "rb") as handle:
                out[os.path.relpath(path, root)] = hashlib.sha256(handle.read()).hexdigest()
        out.update({os.path.relpath(os.path.join(base, d), root): None for d in folders})
    return out


class ReadOnly(unittest.TestCase):
    def test_nothing_is_written_anywhere(self):
        root, work = tmp(self), tmp(self)
        q = question(1)
        a = answer(1, q)
        put(root, q, a, decision(1, a))
        before, repo_before = tree(root), tree(EXAMPLES)
        calls = [call(name, args, n) for n, (name, args, _) in enumerate(Answers.CASES, 1)]
        calls += [call("asq_get", {"id": "ASQ-0001", "by": "X"}, 50), call("asq_get", {"id": "ASQ-0001"}, 51)]
        session(calls, data=root, cwd=work)
        session(calls, cwd=work)
        self.assertEqual(tree(root), before)
        self.assertEqual(tree(EXAMPLES), repo_before)
        self.assertEqual(os.listdir(work), [])

    def test_the_replies_hold_nothing_of_the_machine(self):
        import socket
        root = tmp(self)
        put(root, question(1))
        replies, err, _ = session([call(name, args, n) for n, (name, args, _) in enumerate(Answers.CASES, 1)], data=root)
        text = json.dumps(replies) + err
        for secret in (str(root), str(REPO), os.path.expanduser("~"), socket.gethostname()):
            if len(secret) >= 4:
                self.assertNotIn(secret, text)
        self.assertNotIn("Traceback", text)

    def test_the_same_bytes_in_another_environment(self):
        calls = [call(name, args, n) for n, (name, args, _) in enumerate(Answers.CASES, 1)]
        a = session(calls)[0]
        other = tmp(self)
        b = session(calls, env={"TZ": "Pacific/Kiritimati", "LANG": "C", "LC_ALL": "C", "HOME": str(other), "COLUMNS": "40"})[0]
        self.assertEqual(a, b)
        self.assertEqual(a, session(calls)[0])


if __name__ == "__main__":
    unittest.main()


class Rate(unittest.TestCase):
    def test_more_than_600_calls_a_minute_is_rate_limited_and_the_window_slides(self):
        from asqlib.mcp import Server
        now = [0.0]
        server = Server(clock=lambda: now[0])
        line = json.dumps(call("asq_describe", {})).encode()
        for _ in range(600):
            self.assertIs(server.answer(line)["result"]["isError"], False)
        over = server.answer(line)["result"]
        self.assertEqual((over["isError"], over["structuredContent"]["error"]["code"]), (True, "rate-limited"))
        now[0] = 61.0
        self.assertIs(server.answer(line)["result"]["isError"], False)


class Fresh(unittest.TestCase):
    def test_a_record_written_after_the_server_started_is_seen(self):
        from asqlib.mcp import Server
        root = tmp(self)
        put(root, question(1))
        server = Server(str(root))
        line = json.dumps(call("asq_list", {})).encode()
        self.assertEqual(server.answer(line)["result"]["structuredContent"]["data"]["total"], 1)
        put(root, question(2, text="Another?"))
        self.assertEqual(server.answer(line)["result"]["structuredContent"]["data"]["total"], 2)
