"""ANI is supplied in pounds. The allowance is in pounds and example tax in pence."""

from pathlib import Path

from area import load_rules
from areas.amounts import pounds


def applicable_taper(year, rules):
    taper = rules["taper"]
    return taper if year >= taper["first_year"] else None


def compute(income, year, rules=None):
    rules = load_rules(Path(__file__).parent) if rules is None else rules
    if type(year) is not int or str(year) not in rules["years"]:
        raise ValueError(f"No personal allowance for tax year {year}")
    value = pounds(income if type(income) is int else str(income))
    full = rules["years"][str(year)]["amount"]
    taper = applicable_taper(year, rules)
    if taper is None:
        return full
    excess = max(0, int(value) - taper["income_limit"])
    # Rounding the remainder up is equivalent to taking only whole pounds off.
    return max(0, full - excess // taper["divisor"])


def tax2026(pence, rules, bands):
    allowance = compute(pence // 100, 2026, rules)
    return tax_with_allowance(pence, allowance, bands)


def tax_with_allowance(pence, allowance, bands):
    taxable = max(0, pence - 100 * allowance)
    total = lower = 0
    for upper, rate in bands:
        stop = taxable if upper is None else min(taxable, upper * 100)
        total += max(0, stop - lower) * rate // 100
        lower = stop
    return total
