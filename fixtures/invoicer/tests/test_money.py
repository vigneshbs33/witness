"""R-001: money is Decimal, never float."""

import ast
import pathlib
import unittest
from decimal import Decimal

from invoicer.money import to_money

PACKAGE = pathlib.Path(__file__).resolve().parents[1] / "invoicer"


class MoneyTypeTest(unittest.TestCase):
    def test_package_uses_no_float(self):
        offenders = []
        for path in sorted(PACKAGE.rglob("*.py")):
            tree = ast.parse(path.read_text())
            for node in ast.walk(tree):
                if isinstance(node, ast.Constant) and isinstance(node.value, float):
                    offenders.append(f"{path.name}:{node.lineno} float literal")
                if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "float":
                    offenders.append(f"{path.name}:{node.lineno} float() call")
        self.assertEqual(offenders, [], "money must stay Decimal")

    def test_rounds_half_up(self):
        self.assertEqual(to_money("1.005"), Decimal("1.01"))
        self.assertEqual(to_money(2), Decimal("2.00"))


if __name__ == "__main__":
    unittest.main()
