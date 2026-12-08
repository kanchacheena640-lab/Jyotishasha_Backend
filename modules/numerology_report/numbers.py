"""Numerology numbers -- must match jyotishasha-frontend lib/numerology.ts."""
from __future__ import annotations

from datetime import date

PERSONAL_YEAR = 2027


def _reduce(n: int) -> int:
    return ((n - 1) % 9) + 1


def _digit_sum(text: str) -> int:
    return sum(int(c) for c in text)


def calculate_numbers(dob: str, target_year: int = PERSONAL_YEAR) -> dict:
    """dob is YYYY-MM-DD (already validated at order creation)."""
    parsed = date.fromisoformat(dob)
    year, month, day = dob.split("-")
    return {
        "mulank": _reduce(parsed.day),
        "bhagyank": _reduce(_digit_sum(year + month + day)),
        "personal_year": _reduce(_digit_sum(month + day + str(target_year))),
        "target_year": target_year,
    }
