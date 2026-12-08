"""The caps of the design (12.5), held in time and in size. At each cap the work is done and nothing is lost silently; one past
it, the cut is counted. Each time budget is 3 times what the work takes on a slow machine, so a slow run does not fail it but
a loop that grew too long does."""
import json
import time
import unittest

from asqlib.mcp import TEXT_CAP as MCP_TEXT, Server
from . import snapshots
from .records import answer, put, question
from .support import inproc, tmp, write


def handoff(*rows):
    return json.dumps({"schema": "asq-ask/1", "questions": list(rows)})


class Timed:
    def __enter__(self):
        self.start = time.monotonic()
        return self

    def __exit__(self, *exc):
        self.seconds = time.monotonic() - self.start


def stored(root, n=1):
    return json.loads((root / "questions" / f"ASQ-{n:04d}.json").read_text(encoding="utf-8"))


class Files(unittest.TestCase):
    def test_100_files_are_taken_and_the_101st_is_counted_not_silent(self):
        root, data = tmp(self), tmp(self)
        paths = [str(write(root / "in", f"f{n:04d}.json", handoff({"kind": "RFI", "text": f"Question {n}?"}))) for n in range(101)]
        with Timed() as took:
            code, found, _ = inproc(["collect", *paths, "--date", "2026-01-01", "--data", data])
        self.assertEqual((code, found["data"]["stored"], found["data"]["more"], found["cut"]), (3, 100, 1, True))
        self.assertIn("cut: 1 files not processed", found["notes"])
        self.assertLess(took.seconds, 3 * 15)

    def test_1000_rows_are_taken_and_the_rest_is_counted(self):
        root, data = tmp(self), tmp(self)
        rows = [{"kind": "RFI", "text": f"Question {n}?"} for n in range(1003)]
        path = write(root, "a.json", handoff(*rows))
        with Timed() as took:
            code, found, _ = inproc(["collect", str(path), "--date", "2026-01-01", "--data", data])
        self.assertEqual((code, found["data"]["stored"], found["data"]["more"], found["cut"]), (3, 1000, 3, True))
        self.assertIn("cut: 3 question rows not processed", found["notes"])
        self.assertLess(took.seconds, 3 * 40)


class Texts(unittest.TestCase):
    def test_a_text_at_the_cap_is_kept_whole_and_one_past_it_is_cut_and_said(self):
        root, data = tmp(self), tmp(self)
        path = write(root, "a.json", handoff({"kind": "RFI", "text": "x" * 1000}, {"kind": "RFI", "text": "y" * 1001}))
        code, found, _ = inproc(["collect", str(path), "--date", "2026-01-01", "--data", data])
        self.assertEqual(code, 3)
        self.assertEqual((len(stored(data, 1)["text"]), len(stored(data, 2)["text"])), (1000, 1000))
        self.assertFalse(any(g.startswith("cut:") for g in stored(data, 1)["gap_notes"]))
        self.assertIn("cut: text is longer than 1000 characters", stored(data, 2)["gap_notes"])
        self.assertTrue(found["cut"] and found["data"]["more"] >= 1)

    def test_blocks_at_20_are_kept_and_at_21_are_cut(self):
        root, data = tmp(self), tmp(self)
        path = write(root, "a.json", handoff({"kind": "RFI", "text": "a", "blocks": ["plans:P"] * 20},
                                             {"kind": "RFI", "text": "b", "blocks": ["plans:P"] * 21}))
        inproc(["collect", str(path), "--date", "2026-01-01", "--data", data])
        self.assertEqual((len(stored(data, 1)["blocks"]), len(stored(data, 2)["blocks"])), (20, 20))
        self.assertFalse(any(g.startswith("cut:") for g in stored(data, 1)["gap_notes"]))
        self.assertIn("cut: 1 blocks not stored", stored(data, 2)["gap_notes"])

    def test_evidence_at_20_is_kept_and_at_21_is_cut(self):
        data = put(tmp(self), question(1))
        for n, count in ((1, 20), (2, 21)):
            argv = ["answer", "ASQ-0001", "--text", "t", "--by", "a", "--date", "2026-01-01", "--data", data]
            for i in range(count):
                argv += ["--evidence", f"item {i}"]
            code, found, _ = inproc(argv)
            self.assertEqual((code, found["cut"]), (0, False) if count == 20 else (3, True))
            self.assertEqual(len(json.loads((data / "answers" / f"ANS-{n:04d}.json").read_text(encoding="utf-8"))["evidence"]), 20)

    def test_gap_notes_stop_at_20(self):
        root, data = tmp(self), tmp(self)
        row = {"kind": 1, "text": 2, "why": 3, "asked-by": 4, "priority": 5, "due": 6, "triage": 7,
               "blocks": [f"a:{n}" for n in range(30)], **{f"k{n}": 1 for n in range(5)}}
        inproc(["collect", str(write(root, "a.json", handoff(row))), "--date", "2026-01-01", "--data", data])
        self.assertLessEqual(len(stored(data)["gap_notes"]), 20)


class Folders(unittest.TestCase):
    def test_2000_questions_are_listed_200_at_a_time_with_the_rest_counted(self):
        data = tmp(self)
        for n in range(1, 2001):
            put(data, question(n, text=f"question {n}"))
        with Timed() as took:
            code, found, _ = inproc(["list", "--data", data])
        self.assertEqual((len(found["data"]["items"]), found["data"]["more"], found["data"]["total"]), (200, 1800, 2000))
        self.assertLess(took.seconds, 3 * 10)

    def test_a_snapshot_of_20000_items_is_read_and_one_more_is_counted(self):
        root, data = tmp(self), tmp(self)
        put(data, question(1, blocks=["hunt:T00001"]))
        path = write(root, "big.json", snapshots.doc(items=[(f"T{n:05d}", "11" * 32) for n in range(20000)]))
        with Timed() as took:
            code, answer_, _ = inproc(["gaps", "--data", data, "--catalogue", str(path)])
        self.assertEqual(code, 0)
        self.assertLess(took.seconds, 3 * 5)
        path = write(root, "bigger.json", snapshots.doc(items=[(f"T{n:05d}", "11" * 32) for n in range(20001)]))
        code, answer_, _ = inproc(["gaps", "--data", data, "--catalogue", str(path)])
        self.assertEqual(code, 3)
        self.assertTrue(any(n.startswith("cut:") for n in answer_["notes"]), answer_["notes"])

    def test_a_list_in_a_record_is_shown_100_at_a_time_and_the_cut_is_counted(self):
        data = put(tmp(self), question(1, blocks=[f"plans:P{n}" for n in range(150)]))
        code, found, _ = inproc(["get", "ASQ-0001", "--data", data])
        self.assertEqual(code, 0)
        self.assertTrue(found["cut"] and found["data"]["more"] >= 1)
        self.assertTrue(any(n.startswith("cut: blocks of ASQ-0001 has 150 entries; 100 are shown") for n in found["notes"]))


class Mcp(unittest.TestCase):
    def test_a_text_is_cut_at_the_cap(self):
        data = tmp(self)
        q = question(1, blocks=["x" * 1000] * 100, gap_notes=["y" * 1000] * 100)
        put(data, q, answer(1, q, evidence=["z" * 1000] * 100))
        server = Server(str(data))
        for ident in ("ASQ-0001", "ANS-0001"):
            line = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                               "params": {"name": "asq_get", "arguments": {"id": ident}}})
            with Timed() as took:
                reply = server.answer(line.encode("utf-8"))
            self.assertLessEqual(len(reply["result"]["content"][0]["text"]), MCP_TEXT + 200)
            self.assertLess(len(json.dumps(reply).encode("utf-8")), 1_000_000)
            self.assertLess(took.seconds, 3 * 2)

    def test_a_message_over_a_million_bytes_is_refused_and_the_server_goes_on(self):
        import io
        from asqlib import mcp
        source = io.BytesIO(b"x" * 1_000_100 + b"\n" + json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}).encode() + b"\n")
        sink = io.BytesIO()
        mcp.serve_loop(Server(), source, sink)
        replies = [json.loads(line) for line in sink.getvalue().splitlines()]
        self.assertEqual(replies[0]["error"]["code"], -32600)
        self.assertEqual(replies[1]["id"], 2)


if __name__ == "__main__":
    unittest.main()
