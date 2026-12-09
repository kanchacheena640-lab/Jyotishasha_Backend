"""Numerology numbers -- Mulank/Bhagyank/Personal Year must match jyotishasha-frontend lib/numerology.ts."""
from __future__ import annotations

import re
from datetime import date

PERSONAL_YEAR = 2027

# Lo Shu magic square layout (rows top to bottom).
LO_SHU_LAYOUT = ((4, 9, 2), (3, 5, 7), (8, 1, 6))

# Chaldean letter values (9 is not assigned to letters).
CHALDEAN = {
    **dict.fromkeys("AIJQY", 1), **dict.fromkeys("BKR", 2), **dict.fromkeys("CGLS", 3),
    **dict.fromkeys("DMT", 4), **dict.fromkeys("EHNX", 5), **dict.fromkeys("UVW", 6),
    **dict.fromkeys("OZ", 7), **dict.fromkeys("FP", 8),
}

# Mulank pair table shown on /love-compatibility-by-date-of-birth (frontend lib/numerologyCompat.ts FIT).
FIT = {
    1: ([2, 3, 5, 9], [6, 8]), 2: ([1, 3, 6], [4, 8, 9]), 3: ([1, 2, 6, 9], [5, 7]),
    4: ([1, 5, 6, 7], [2, 4, 9]), 5: ([1, 4, 5, 6], [3]), 6: ([2, 3, 5, 6, 9], [1]),
    7: ([2, 4, 6], [3, 8]), 8: ([3, 5, 6], [1, 2, 9]), 9: ([1, 3, 6, 9], [2, 4, 8]),
}
_RANK = {"harmony": 0, "balanced": 1, "patience": 2}


def _reduce(n: int) -> int:
    return ((n - 1) % 9) + 1


def _digit_sum(text: str) -> int:
    return sum(int(c) for c in text)


def pair_fit(a: int, b: int) -> str:
    def one(x, y):
        harmony, patience = FIT[x]
        return "harmony" if y in harmony else "patience" if y in patience else "balanced"
    p, q = one(a, b), one(b, a)
    return p if _RANK[p] >= _RANK[q] else q


def lo_shu(dob: str, mulank: int, bhagyank: int) -> dict:
    """Digits of the DOB (zeros ignored) plus Bhagyank, plus Mulank when the birth day has two digits
    (the common Indian Lo Shu convention). Returns counts per number 1-9, repeated and missing lists."""
    digits = [int(c) for c in dob.replace("-", "") if c != "0"]
    digits.append(bhagyank)
    if int(dob[8:10]) > 9:
        digits.append(mulank)
    counts = {n: digits.count(n) for n in range(1, 10)}
    return {
        "counts": counts,
        "repeated": [n for n in range(1, 10) if counts[n] > 1],
        "missing": [n for n in range(1, 10) if counts[n] == 0],
        "grid": [[str(n) * counts[n] if counts[n] else "—" for n in row] for row in LO_SHU_LAYOUT],
    }


def name_number(name: str) -> dict | None:
    """Chaldean name number for a Latin-script name; None when the name has no Latin letters."""
    letters = re.sub(r"[^A-Z]", "", (name or "").upper())
    if not letters:
        return None
    compound = sum(CHALDEAN[c] for c in letters)
    return {"compound": compound, "number": _reduce(compound)}


def personal_months(personal_year: int) -> list[int]:
    return [_reduce(personal_year + m) for m in range(1, 13)]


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


def full_profile(name: str, dob: str, target_year: int = PERSONAL_YEAR) -> dict:
    n = calculate_numbers(dob, target_year)
    nn = name_number(name)
    return {
        **n,
        "weekday": date.fromisoformat(dob).weekday(),  # 0 = Monday
        "lo_shu": lo_shu(dob, n["mulank"], n["bhagyank"]),
        "name_number": nn,
        "mulank_bhagyank_fit": pair_fit(n["mulank"], n["bhagyank"]),
        "name_mulank_fit": pair_fit(nn["number"], n["mulank"]) if nn else None,
        "personal_months": personal_months(n["personal_year"]),
    }
