"""The scenarios: invented end-to-end runs, each with the exit of every step and the states it must end in."""
import unittest
from unittest import mock

from asqlib import scenarios
from .support import run_json


class Scenarios(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.results = scenarios.run_all()

    def test_there_are_six_or_more_and_every_one_passes(self):
        self.assertGreaterEqual(len(self.results), 6)
        for result in self.results:
            with self.subTest(result["name"]):
                self.assertEqual(result["problems"], [])

    def test_the_scenarios_the_design_names_are_all_there(self):
        have = {r["name"] for r in self.results}
        for name in ("hunt-to-asq", "hostile-text", "empty-intake", "duplicate-intake", "stale-answer", "missing-reason",
                     "stale-decision", "unknown-kind", "duplicate-id", "model-answer", "expired-question",
                     "superseded-question"):
            self.assertIn(name, have)

    def test_every_state_is_reached_by_some_scenario_or_the_examples(self):
        from pathlib import Path
        text = "".join((Path(scenarios.ROOT) / n / "scenario.toml").read_text(encoding="utf-8") for n in scenarios.names())
        for state in ("accepted-stated", "rejected-stated", "answered", "open", "superseded"):
            self.assertIn(f'= "{state}"', text)

    def test_a_wrong_expected_exit_or_state_fails_the_run(self):
        real = scenarios.command

        def wrong(argv):
            code, document = real(argv)
            return (0 if code == 3 else code), document

        with mock.patch.object(scenarios, "command", side_effect=wrong):
            self.assertFalse(scenarios.run_one("stale-answer")["ok"])
        with mock.patch.object(scenarios, "envelope_problems", return_value=["a made-up problem"]):
            self.assertFalse(scenarios.run_one("empty-intake")["ok"])

    def test_the_envelope_check_finds_a_cut_that_is_not_counted_and_a_traceback(self):
        base = {"schema": "library-answer/1", "library": "asq", "version": "x", "command": "c", "ok": True, "private": False,
                "notes": [], "cut": False, "data": {}}
        self.assertEqual(scenarios.envelope_problems(base), [])
        self.assertTrue(scenarios.envelope_problems({**base, "cut": True}))
        self.assertTrue(scenarios.envelope_problems({**base, "notes": ["Traceback (most recent call last)"]}))
        self.assertTrue(scenarios.envelope_problems({k: v for k, v in base.items() if k != "notes"}))

    def test_the_command(self):
        code, found, _ = run_json(["scenarios"])
        self.assertEqual((code, found["ok"], found["data"]["failed"]), (0, True, 0))
        self.assertGreaterEqual(found["data"]["total"], 6)


if __name__ == "__main__":
    unittest.main()
