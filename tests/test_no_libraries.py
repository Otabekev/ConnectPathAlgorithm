"""
Proof for the professor: our code uses NO ready-made algorithm libraries.

Checks every engine/*.py file (the algorithms), app/*.py file (the web layer)
and perf/*.py file (the benchmark), so no sorting sneaks in anywhere. Each file
is read as a syntax tree, so
words in comments and docstrings don't count, and fails if it finds:
  * imports of heapq, bisect, queue, networkx, sortedcontainers
  * collections.deque
  * calls to sorted(...) or any .sort(...)
"""
import ast
import pathlib
import unittest

PROJECT_ROOT = pathlib.Path(__file__).resolve().parent.parent
ENGINE_DIR = PROJECT_ROOT / "engine"
APP_DIR = PROJECT_ROOT / "app"
PERF_DIR = PROJECT_ROOT / "perf"

FORBIDDEN_MODULES = {"heapq", "bisect", "queue", "networkx", "sortedcontainers"}
FORBIDDEN_FROM_IMPORTS = {("collections", "deque")}
FORBIDDEN_FUNCTIONS = {"sorted"}
FORBIDDEN_ATTRIBUTES = {"sort", "deque"}


def find_violations(source, filename="<string>"):
    problems = []
    for node in ast.walk(ast.parse(source, filename=filename)):
        where = f"{filename}:{getattr(node, 'lineno', '?')}"
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".")[0] in FORBIDDEN_MODULES:
                    problems.append(f"{where} imports {alias.name}")
        elif isinstance(node, ast.ImportFrom):
            module = (node.module or "").split(".")[0]
            if module in FORBIDDEN_MODULES:
                problems.append(f"{where} imports from {node.module}")
            for alias in node.names:
                if (module, alias.name) in FORBIDDEN_FROM_IMPORTS:
                    problems.append(f"{where} imports {module}.{alias.name}")
        elif isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Name) and func.id in FORBIDDEN_FUNCTIONS:
                problems.append(f"{where} calls {func.id}()")
            if isinstance(func, ast.Attribute) and func.attr in FORBIDDEN_ATTRIBUTES:
                problems.append(f"{where} calls .{func.attr}()")
    return problems


class TestNoLibraryShortcuts(unittest.TestCase):
    def test_engine_is_hand_written(self):
        self.assert_clean(ENGINE_DIR, at_least=10)

    def test_app_layer_is_clean_too(self):
        self.assert_clean(APP_DIR, at_least=4)

    def test_benchmark_tools_are_clean_too(self):
        # Even the medians in the benchmark use our merge sort.
        self.assert_clean(PERF_DIR, at_least=3)

    def assert_clean(self, directory, at_least):
        files = [p for p in directory.glob("*.py")]
        self.assertGreaterEqual(len(files), at_least, f"too few files in {directory}")
        problems = []
        for path in files:
            problems += find_violations(path.read_text(encoding="utf-8"),
                                        f"{directory.name}/{path.name}")
        self.assertEqual(problems, [], "\n" + "\n".join(problems))

    def test_checker_catches_violations(self):
        # Make sure the guard itself works, so a pass actually means something.
        bad = (
            "import heapq\n"
            "from collections import deque\n"
            "from bisect import insort\n"
            "x = sorted([3, 1])\n"
            "y = [2, 1]\n"
            "y.sort()\n"
        )
        self.assertEqual(len(find_violations(bad)), 5)
        self.assertEqual(find_violations("# heapq and sorted() in a comment\n"
                                         "'''sorted() in a docstring'''\n"), [])


if __name__ == "__main__":
    unittest.main()
