"""Invoice totals: subtotal, tax and total, all in Decimal."""

from dataclasses import dataclass, field
from decimal import Decimal

from .money import money_sum, to_money


@dataclass
class Line:
    """One invoice line: a SKU, a unit price and a quantity."""

    sku: str
    unit_price: Decimal
    quantity: int = 1

    def amount(self) -> Decimal:
        """Line total: unit price times quantity, rounded to 2 places."""
        return to_money(self.unit_price * self.quantity)


@dataclass
class Invoice:
    """A set of lines, with tax applied to the subtotal."""

    lines: list = field(default_factory=list)

    def subtotal(self) -> Decimal:
        """Sum of the line amounts."""
        return money_sum(line.amount() for line in self.lines)

    def tax(self, rate) -> Decimal:
        """Tax on the subtotal at `rate` (0.0825 means 8.25%), rounded half up."""
        return to_money(self.subtotal() * Decimal(str(rate)))

    def total(self, rate) -> Decimal:
        """Subtotal plus tax."""
        return to_money(self.subtotal() + self.tax(rate))
