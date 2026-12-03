"""Independent standard residential SDLT. Prices are pounds, rates are percentages."""

from datetime import date
from decimal import Decimal
import json
import sys


def schedule(day):
    if date.fromisoformat(day).isoformat() != day or day < "2014-12-03":
        raise ValueError("No SDLT schedule for this date")
    if day == "2014-12-03":
        return [(0, 0), (125000, 1), (250000, 3), (500000, 4), (1000000, 5), (2000000, 7)]
    if "2020-07-08" <= day <= "2021-06-30":
        lower = [(0, 0), (500000, 5)]
    elif "2021-07-01" <= day <= "2021-09-30" or "2022-09-23" <= day <= "2025-03-31":
        lower = [(0, 0), (250000, 5)]
    else:
        lower = [(0, 0), (125000, 2), (250000, 5)]
    return lower + [(925000, 10), (1500000, 12)]


def tax(effective_date, price_pounds):
    if type(price_pounds) not in (int, Decimal) or price_pounds < 0:
        raise ValueError("Expected a non-negative price")
    numerator, denominator = price_pounds.as_integer_ratio()
    price, remainder = divmod(numerator * 100, denominator)
    if remainder:
        raise ValueError("Expected whole pence")
    remaining = price
    duty = 0
    for lower, rate in reversed(schedule(effective_date)):
        if remaining > lower * 100:
            if effective_date == "2014-12-03":
                return price * rate // 10000
            duty += (remaining - lower * 100) * rate
            remaining = lower * 100
    return duty // 10000


if __name__ == "__main__":
    request = json.load(sys.stdin, parse_int=Decimal, parse_float=Decimal)
    print(f'{{"tax_pounds": {Decimal(tax(**request))}}}')
