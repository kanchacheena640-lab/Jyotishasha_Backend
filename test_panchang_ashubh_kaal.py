"""
test_panchang_ashubh_kaal.py
----------------------------
Gulika Kaal, Yamaganda and Bhadra (Vishti Karan) in calculate_panchang.

* Gulika / Yamaganda: the standard weekday part of the 8 equal daytime parts
  (Sunday Gulika 15:00-16:30 and Yamaganda 12:00-13:30 for a 06:00-18:00 day, etc.).
* Karan cycle: slots 2..57 are the 7 movable karans 8 times, so Vishti is slots
  8, 15, ..., 57; 58/59/60 are Shakuni/Chatushpada/Naga.
* Bhadra uses REAL Swiss Ephemeris positions: every reported period really is
  Vishti inside and not Vishti just outside its unclipped edges.

No database, Celery or network.  Run:  python test_panchang_ashubh_kaal.py
"""

import sys
from datetime import date, datetime, timedelta

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from services.panchang_engine import (
    _gulika_kaal, _yamaganda, _karan_name_for_slot, _karan_at, _is_vishti_slot,
    calculate_panchang,
)

LUCKNOW = (26.8467, 80.9462)
FMT = "%Y-%m-%d %H:%M"
passed = failed = 0


def check(label, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
        print(f"  PASS: {label}")
    else:
        failed += 1
        print(f"  FAIL: {label} {detail}")


print("Gulika / Yamaganda weekday parts (06:00-18:00 day)")
# 2026-11-29 is a Sunday.
expected = {
    "Sunday":    ("15:00", "12:00"),
    "Monday":    ("13:30", "10:30"),
    "Tuesday":   ("12:00", "09:00"),
    "Wednesday": ("10:30", "07:30"),
    "Thursday":  ("09:00", "06:00"),
    "Friday":    ("07:30", "15:00"),
    "Saturday":  ("06:00", "13:30"),
}
for i in range(7):
    d = datetime(2026, 11, 29, 6, 0) + timedelta(days=i)
    sunrise, sunset = d, d.replace(hour=18)
    g, _ = _gulika_kaal(sunrise, sunset)
    y, ye = _yamaganda(sunrise, sunset)
    day = d.strftime("%A")
    check(f"{day} gulika starts {expected[day][0]}", g.strftime("%H:%M") == expected[day][0], g)
    check(f"{day} yamaganda starts {expected[day][1]}", y.strftime("%H:%M") == expected[day][1], y)
    check(f"{day} yamaganda lasts 90 min", (ye - y) == timedelta(minutes=90))

print("Karan cycle")
vishti = [s for s in range(1, 61) if _is_vishti_slot(s)]
check("Vishti slots are 8,15,...,57", vishti == [8, 15, 22, 29, 36, 43, 50, 57], vishti)
check("slot 1 Kimstughna", _karan_name_for_slot(1) == "Kimstughna")
check("slot 58 Shakuni", _karan_name_for_slot(58) == "Shakuni")
check("slot 59 Chatushpada", _karan_name_for_slot(59) == "Chatushpada")
check("slot 60 Naga", _karan_name_for_slot(60) == "Naga")
check("slot 29 (Purnima 1st half) still Vishti, as Holi engine expects", _karan_name_for_slot(29) == "Vishti (Bhadra)")

print("calculate_panchang keys + real-ephemeris Bhadra, 60 days")
days_with_bhadra = 0
start = date(2026, 12, 1)
for i in range(60):
    d = start + timedelta(days=i)
    p = calculate_panchang(d, *LUCKNOW, "en")
    if i == 0:
        for key in ("gulika_kaal", "yamaganda", "bhadra"):
            check(f"key {key} present", key in p)
        b = p["bhadra"]
        check("bhadra has website fields", {"is_bhadra", "description", "description_hi", "periods"} <= set(b))
        check("Hindi panchang keeps same keys", "bhadra" in calculate_panchang(d, *LUCKNOW, "hi"))
    b = p["bhadra"]
    if b["is_bhadra"]:
        days_with_bhadra += 1
        if b["bhadra_start"] != b["periods"][0]["start"]:
            check(f"{d} bhadra_start = first period", False)
    for per in b["periods"]:
        s = datetime.strptime(per["start"], FMT)
        e = datetime.strptime(per["end"], FMT)
        mid = s + (e - s) / 2
        if not (e > s and _karan_at(mid)[0] == "Vishti (Bhadra)"):
            check(f"{d} period {per} is Vishti inside", False)
        if not per["starts_before_sunrise"] and _karan_at(s - timedelta(minutes=2))[0] == "Vishti (Bhadra)":
            check(f"{d} period starts at a real karan change", False, per)
        if not per["continues_after_next_sunrise"] and _karan_at(e + timedelta(minutes=2))[0] == "Vishti (Bhadra)":
            check(f"{d} period ends at a real karan change", False, per)
# Vishti occurs 8 times a lunar month (~9-13 h each): ~16 periods in 60 days, each touching 1-2 Panchang days.
check(f"days with Bhadra in 60 days plausible ({days_with_bhadra})", 24 <= days_with_bhadra <= 40)

print(f"\nRESULT: {passed} passed, {failed} failed")
sys.exit(1 if failed else 0)
