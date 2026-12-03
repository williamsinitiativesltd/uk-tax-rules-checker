"""Independent basic personal allowance, in whole pounds."""

from decimal import Decimal
import json
import sys

AMOUNTS = (6475, 6475, 7475, 8105, 9440, 10000, 10600, 11000, 11500, 11850,
           12500, 12500, 12570, 12570, 12570, 12570, 12570, 12570, 12570, 12570, 12570, 12570)


def allowance(tax_year_start, adjusted_net_income_pounds):
    for value in (tax_year_start, adjusted_net_income_pounds):
        if type(value) not in (int, Decimal) or not Decimal(value).is_finite() or value < 0 or value != Decimal(value).to_integral_value():
            raise ValueError("Expected non-negative whole numbers")
    if not 2009 <= tax_year_start < 2009 + len(AMOUNTS):
        raise ValueError("No allowance for this tax year")
    tax_year_start = int(tax_year_start)
    adjusted_net_income_pounds = int(adjusted_net_income_pounds)
    full = AMOUNTS[tax_year_start - 2009]
    excess = max(0, adjusted_net_income_pounds - 100000) if tax_year_start >= 2010 else 0
    remaining = max(0, full * 2 - excess)
    return (remaining + 1) // 2


if __name__ == "__main__":
    request = json.load(sys.stdin, parse_int=Decimal, parse_float=Decimal)
    print(json.dumps({"allowance_pounds": allowance(**request)}))
