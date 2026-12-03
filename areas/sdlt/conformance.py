"""Sample each dated Table A and compare the duty on its transaction price."""

from datetime import date
from fractions import Fraction

from area import DAY, rule_periods
from areas.amounts import broad_pounds
from presentation import long_date, money
from .calculator import compute

VENDOR = "sdlt"
OUTPUT = "tax_pounds"
INPUT = {"effective_date": {"type": "string", "format": "date"},
         "price_pounds": {"type": "number", "minimum": 0, "multipleOf": 0.01}}


def published(rows):
    for r in rows:
        price = int(r["price_gbp"])
        description = "worked example" if r.lean else "band boundary check"
        yield dict(description=f"{long_date(r['date'])}, {money(price)}: {description}",
                   input=dict(effective_date=r["date"], price_pounds=price),
                   expected={OUTPUT: r["expected"]}, provision=r["provision"], also_proved=r.lean)


def sample(rules, rng):
    periods = rule_periods(rules)
    rng.shuffle(periods)

    def row(day, price):
        result = compute(str(price), day, rules)
        return dict(input=dict(effective_date=day.isoformat(), price_pounds=price),
                    expected={OUTPUT: result.total}, provision=result.version_citation)

    for start, end, version in periods:
        last = end - DAY if end else date.max
        for day in dict.fromkeys((start, min(start + DAY, last), max(start, last - DAY), last)):
            yield row(day, version["bands"][-1]["lower"])
        for band in version["bands"]:
            lower = band["lower"]
            # These band limits fit in a JSON number that round-trips both penny neighbours.
            for pennies in (lower * 100 - 1, lower * 100 + 1):
                if pennies > 0:
                    yield row(start, pennies / 100)
            edges = [lower]
            rate = int(Fraction(band["rate"]) * 100)
            if rate:
                # First pound where this band's contribution reaches another whole pound.
                edges.append(lower + (100 + rate - 1) // rate)
            for edge in edges:
                for delta in (-1, 0, 1):
                    if edge + delta >= 0:
                        yield row(start, edge + delta)

    # On the slab day both divisibility and the size of a misread price affect the reply.
    for price, token in ((0, "-0.0"), (234567, "234567.000"), (234568, "234568.000"),
                         (250000.01, "25000001e-2")):
        yield dict(row(date(2014, 12, 3), price), number_tokens={"price_pounds": token})

    while True:
        start, end, version = rng.choice(periods)
        last = end - DAY if end else date.max
        day = start + rng.randint(0, (last - start).days) * DAY
        yield row(day, broad_pounds(rng))

        band = rng.choice([band for band in version["bands"] if Fraction(band["rate"])])
        rate = int(Fraction(band["rate"]) * 100)
        lower = band["lower"]
        width = (band["upper"] or 2 * band["lower"]) - lower
        pounds = rng.randint(1, width * rate // 100)
        edge = lower + (pounds * 100 + rate - 1) // rate
        for delta in (-1, 0, 1):
            yield row(day, edge + delta)
