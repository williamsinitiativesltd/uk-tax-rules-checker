"""Exact pound amounts accepted by both reference calculators."""

from decimal import Decimal, InvalidOperation
import re


def pounds(amount):
    if isinstance(amount, str) and not re.fullmatch(r"-?[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?", amount):
        raise ValueError("Expected a decimal amount in pounds")
    try:
        value = Decimal(amount)
    except InvalidOperation as exc:
        raise ValueError("Expected a decimal amount in pounds") from exc
    if not value.is_finite() or value < 0:
        raise ValueError("Expected a non-negative finite amount")
    _, digits, exponent = value.as_tuple()
    if exponent < -2 and any(digits[exponent + 2:]):
        raise ValueError("Expected an amount in whole pence")
    return value if value else Decimal(0)


def broad_pounds(rng):
    return rng.randrange(10 ** rng.randint(1, 26))
