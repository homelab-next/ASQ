"""The checker shares nothing with the library: it imports the standard library only, and no asqlib module."""
import ast
import os
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LINT = os.path.join(ROOT, "asqlib", "lint.py")


def imported_roots(tree):
    roots = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots += [(a.name.split(".")[0], 0) for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            roots.append(((node.module or "").split(".")[0], node.level))
    return roots


class Independent(unittest.TestCase):
    def setUp(self):
        with open(LINT, encoding="utf-8") as fh:
            self.tree = ast.parse(fh.read())

    def test_only_the_standard_library_is_imported(self):
        for name, level in imported_roots(self.tree):
            with self.subTest(name):
                self.assertEqual(level, 0, "a relative import")
                self.assertIn(name, sys.stdlib_module_names)
                self.assertNotEqual(name, "asqlib")

    def test_no_import_is_hidden_in_a_call(self):
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Call):
                fn = node.func
                name = fn.id if isinstance(fn, ast.Name) else getattr(fn, "attr", "")
                self.assertNotIn(name, ("__import__", "import_module", "exec", "eval"))

    def test_it_imports_no_network_or_process_library(self):
        banned = {"socket_server", "subprocess", "urllib", "http", "requests", "ftplib", "smtplib", "multiprocessing", "ssl"}
        for name, _ in imported_roots(self.tree):
            self.assertNotIn(name, banned)

    def test_it_names_no_other_module_of_the_package(self):
        import re
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                self.assertNotRegex(node.value, r"\basqlib\.(?!lint\b)\w+")

    def test_it_runs_without_the_package_importing_any_other_module(self):
        code = ("import sys; import asqlib.lint; "
                "print(sorted(m for m in sys.modules if m.startswith('asqlib.') and m != 'asqlib.lint'))")
        done = subprocess.run([sys.executable, "-B", "-c", code], cwd=ROOT, capture_output=True, timeout=60,
                              env={"PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": ROOT})
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout.decode().strip(), "[]", "importing the checker pulled in the library")

    def test_the_public_names_exist(self):
        import asqlib.lint as lint
        for name in ("check_folder", "derive_states", "check_answer", "check_context", "main"):
            self.assertTrue(callable(getattr(lint, name)))


if __name__ == "__main__":
    unittest.main()
