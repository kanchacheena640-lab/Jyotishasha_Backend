"""BC-2 -- avakhada block vs AstroSage reference chart
(15-08-1990 10:30 New Delhi, Lahiri). Run: python test_avakhada.py"""
from full_kundali_api import calculate_planet_positions
from services.avakhada import build_avakhada, _karan_name

ok = fail = 0
def check(label, cond):
    global ok, fail
    ok, fail = (ok + 1, fail) if cond else (ok, fail + 1)
    print(("  PASS: " if cond else "  FAIL: ") + label)

a = build_avakhada(calculate_planet_positions("1990-08-15", "10:30", 28.6167, 77.2167), "1990-08-15", "10:30")
check("tithi Krishna Dashami", a["tithi"]["en"] == "Dashami" and a["paksha"]["en"] == "Krishna")
check("yoga Vyaghata", a["yoga"]["en"] == "Vyaghata")
check("karan Vanija", a["karan"]["en"] == "Vanija")
check("varna/vashya/yoni/gana/nadi", (a["varna"]["en"], a["vashya"]["en"], a["yoni"]["en"], a["gana"]["en"], a["nadi"]["en"]) == ("Vaishya", "Chatushpada", "Sarpa", "Manushya", "Antya"))
check("nakshatra lord Moon, balance 3Y 3M ~20D", a["nakshatra_lord"] == "Moon" and (a["dasha_balance"]["years"], a["dasha_balance"]["months"]) == (3, 3) and 17 <= a["dasha_balance"]["days"] <= 22)
check("lagna lord / rashi lord / weekday", (a["lagna_lord"], a["rashi_lord"], a["weekday"]["en"]) == ("Mercury", "Venus", "Wednesday"))
check("karan slot edges", _karan_name(0, 1) == "Kimstughna" and _karan_name(0, 6.5) == "Bava" and _karan_name(0, 354) == "Naga" and _karan_name(0, 343) == "Shakuni")
check("missing Moon -> None", build_avakhada([], "1990-08-15", "10:30") is None)
print(f"\nRESULTS: {ok} passed, {fail} failed")
raise SystemExit(1 if fail else 0)
