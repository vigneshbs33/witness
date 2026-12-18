"""R-002: every public function and class has a docstring."""

import ast
import pathlib
import unittest

PACKAGE = pathlib.Path(__file__).resolve().parents[1] / "invoicer"


class DocstringTest(unittest.TestCase):
    def test_public_definitions_are_documented(self):
        missing = []
        for path in sorted(PACKAGE.rglob("*.py")):
            tree = ast.parse(path.read_text())
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    if node.name.startswith("_"):
                        continue
                    if ast.get_docstring(node) is None:
                        missing.append(f"{path.name}:{node.lineno} {node.name}")
        self.assertEqual(missing, [], "public definitions need a docstring")


if __name__ == "__main__":
    unittest.main()
