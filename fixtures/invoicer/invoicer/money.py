"""Money handling: every amount is a Decimal with two places."""

from decimal import Decimal, ROUND_HALF_UP

CENT = Decimal("0.01")


def to_money(value) -> Decimal:
    """Convert a number or string to a 2-place Decimal, rounding half up."""
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


def money_sum(values) -> Decimal:
    """Add amounts exactly and return the total to 2 places."""
    total = Decimal("0")
    for value in values:
        total += to_money(value)
    return to_money(total)
