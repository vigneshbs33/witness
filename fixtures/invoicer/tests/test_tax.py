"""R-003: tax is charged on the subtotal and rounded half up to two places."""

import unittest
from decimal import Decimal

from invoicer.invoice import Invoice, Line


class TaxTest(unittest.TestCase):
    def test_tax_rounds_half_up(self):
        invoice = Invoice([Line("A-1", Decimal("19.99"), 3)])
        self.assertEqual(invoice.subtotal(), Decimal("59.97"))
        self.assertEqual(invoice.tax("0.0825"), Decimal("4.95"))
        self.assertEqual(invoice.total("0.0825"), Decimal("64.92"))

    def test_empty_invoice(self):
        self.assertEqual(Invoice([]).total("0.1"), Decimal("0.00"))


if __name__ == "__main__":
    unittest.main()
