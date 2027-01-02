"""Best Baby Delivery Date & Time report (personalized by the mother's chart): deterministic evidence.

Input is only the mother's birth date, time and place. For the next 90 days we:
1. score each day with the same child-birth muhurat rules the website shows (rules/childbirth.json),
2. look inside that day's auspicious Chaughadiya slots + Abhijit (Rahu Kaal, Gulika, Yamaganda and
   Bhadra removed) every 10 minutes and keep moments where
     - the Moon is NOT in a Gand Mool nakshatra (for the baby),
     - the mother's Tara bal is not Vipat/Pratyari/Vadha,
     - the mother's Chandra bal is not 4th/8th/12th,
3. rate the baby's lagna at each kept moment (lagna lord placement, Jupiter, malefics in lagna, Moon)
   and note the raj yogas in the baby's chart (delivery_date_yogas).

If the parents choose the delivery month, the 90 days are taken around that month and the top 5 come
from it first; the nearest good dates outside it only fill the gap.

Every fact in the report is computed here; no AI text is involved.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from typing import Callable, List, Optional

from modules.payments.baby_kundali_evidence import (
    CHANDRA_BAD, CHANDRA_GOOD, GAND_MOOL, NAKSHATRAS, NAKSHATRAS_HI, PLANETS_HI, SIGNS, SIGNS_HI,
    SYLLABLES, SYLLABLES_HI, TARA_BAD, TARA_GOOD, WEEKDAYS_HI, chandra_house, nakshatra_index,
    sign_index, tara_bal,
)

from modules.payments.delivery_date_yogas import rajyogas

PRODUCT_SLUG = "baby_delivery_date_report"
WINDOW_DAYS = 90
STEP_MIN = 10
SITE_GOOD_SCORE = 4          # same cut-off the website month pages use
TOP_DATES = 5
TOP_MIN_GAP_DAYS = 4
MONTH_LEAD_DAYS = 30         # days checked before a chosen delivery month
MAX_MONTHS_AHEAD = 9
RAJYOG_BONUS = 1             # only orders good windows and dates; never makes a rejected one good
STRICT_AVOID_TITHIS = {4, 8, 9, 14}   # + Amavasya (30); Purnima (15) stays neutral as on the website

TARA_NAMES = {1: ("Janma", "जन्म"), 2: ("Sampat", "सम्पत"), 3: ("Vipat", "विपत"), 4: ("Kshema", "क्षेम"),
              5: ("Pratyari", "प्रत्यरि"), 6: ("Sadhaka", "साधक"), 7: ("Vadha", "वध"), 8: ("Mitra", "मित्र"),
              9: ("Ati-Mitra", "अति-मित्र")}
SIGN_LORD = ["Mars", "Venus", "Mercury", "Moon", "Sun", "Mercury", "Venus", "Mars", "Jupiter", "Saturn",
             "Saturn", "Jupiter"]
KENDRA_TRIKONA = {1, 4, 5, 7, 9, 10}
DUSTHANA = {6, 8, 12}
MALEFICS = ("Saturn", "Mars", "Rahu", "Ketu")


class DeliveryDateEvidenceError(Exception):
    pass


def _tomorrow_ist() -> date:
    return (datetime.utcnow() + timedelta(hours=5, minutes=30)).date() + timedelta(days=1)


def parse_delivery_month(value, today: Optional[date] = None) -> Optional[str]:
    """"YYYY-MM" from this month up to MAX_MONTHS_AHEAD, None when not chosen; ValueError otherwise."""
    if value is None or value == "":
        return None
    if not isinstance(value, str) or not re.fullmatch(r"20\d{2}-(0[1-9]|1[0-2])", value):
        raise ValueError("delivery_month must be YYYY-MM.")
    today = today or _tomorrow_ist() - timedelta(days=1)
    ahead = (int(value[:4]) - today.year) * 12 + int(value[5:]) - today.month
    if not 0 <= ahead <= MAX_MONTHS_AHEAD:
        raise ValueError(f"delivery_month must be from this month to {MAX_MONTHS_AHEAD} months ahead.")
    return value


def _top_for_month(out_days: List[dict], month: str) -> List[dict]:
    """Up to TOP_DATES dates: the chosen month's best days (spread out first), then its okay days,
    then the nearest best days outside it."""
    top: List[dict] = []

    def spread(x):
        d = date.fromisoformat(x["date"])
        return all(abs((d - date.fromisoformat(t["date"])).days) >= TOP_MIN_GAP_DAYS for t in top)

    inside = [x for x in out_days if x["date"][:7] == month]
    for status in ("best", "ok"):
        pool = sorted([x for x in inside if x["status"] == status], key=lambda x: -x["total"])
        for strict in (True, False):
            for x in pool:
                if len(top) < TOP_DATES and x not in top and (not strict or spread(x)):
                    top.append(x)
    first = date.fromisoformat(f"{month}-01")
    last = (first + timedelta(days=31)).replace(day=1) - timedelta(days=1)

    def distance(x):
        d = date.fromisoformat(x["date"])
        return (first - d).days if d < first else (d - last).days

    near = [x for x in out_days if x["status"] == "best" and x["date"][:7] != month]
    top += sorted(near, key=lambda x: (distance(x), -x["total"]))[:TOP_DATES - len(top)]
    return sorted(top, key=lambda x: x["date"])


def _planets(positions) -> dict:
    out = {}
    for p in positions or []:
        name = str(p.get("name", ""))
        out["Lagna" if name.startswith("Ascendant") else name] = p
    return out


def _hm(s: str) -> int:
    h, m = s.split(":")
    return int(h) * 60 + int(m)


def _fmt(mins: int) -> str:
    return f"{mins // 60:02d}:{mins % 60:02d}"


def _blocked(p: dict, d: date) -> List[tuple]:
    out = []
    for key in ("rahu_kaal", "gulika_kaal", "yamaganda"):
        v = p.get(key) or {}
        if v.get("start") and v.get("end"):
            out.append((_hm(v["start"]), _hm(v["end"])))
    day = d.isoformat()
    for per in ((p.get("bhadra") or {}).get("periods") or []):
        s, e = per.get("start", ""), per.get("end", "")
        s_m = _hm(s[11:16]) if s[:10] == day else (0 if s[:10] < day else None)
        e_m = _hm(e[11:16]) if e[:10] == day else (24 * 60 if e[:10] > day else None)
        if s_m is not None and e_m is not None:
            out.append((s_m, e_m))
    return out


def _slots(p: dict) -> List[dict]:
    """Auspicious daytime windows: Amrit/Shubh/Labh Chaughadiya + Abhijit."""
    slots = []
    for c in ((p.get("chaughadiya") or {}).get("day") or []):
        if c.get("nature_en") == "shubh":
            slots.append({"name": c["name_en"], "start": _hm(c["start"]), "end": _hm(c["end"])})
    ab = p.get("abhijit_muhurta") or {}
    if ab.get("start"):
        slots.append({"name": "Abhijit", "start": _hm(ab["start"]), "end": _hm(ab["end"])})
    return slots


def _lagna_rating(pl: dict) -> tuple:
    """(score, facts) for the baby's lagna at one moment."""
    lagna = sign_index(pl["Lagna"]["sign"])
    lord = SIGN_LORD[lagna]
    lord_house = int(pl[lord]["house"])
    jup_house = int(pl["Jupiter"]["house"])
    moon_house = int(pl["Moon"]["house"])
    score, plus, minus = 0, [], []
    if lord_house in KENDRA_TRIKONA:
        score += 2; plus.append("lord_good")
    elif lord_house in DUSTHANA:
        score -= 2; minus.append("lord_dusthana")
    if jup_house in KENDRA_TRIKONA:
        score += 1; plus.append("jupiter_good")
    in_lagna = [m for m in MALEFICS if int(pl[m]["house"]) == 1]
    score -= len(in_lagna)
    if moon_house in DUSTHANA:
        score -= 1; minus.append("moon_dusthana")
    gaja = ((sign_index(pl["Jupiter"]["sign"]) - sign_index(pl["Moon"]["sign"])) % 12) in (0, 3, 6, 9)
    if gaja:
        score += 1; plus.append("gajakesari")
    return score, {"lagna": lagna, "lagna_lord": lord, "lord_house": lord_house, "jupiter_house": jup_house,
                   "malefics_in_lagna": in_lagna, "gajakesari": gaja, "plus": plus, "minus": minus}


def _moment(d: date, mins: int, lat, lon, m_nak: int, m_sign: int, positions_fn) -> dict:
    pl = _planets(positions_fn(d.isoformat(), _fmt(mins), lat, lon))
    moon = pl["Moon"]
    nak = nakshatra_index(moon["nakshatra"])
    pada = int(moon["pada"])
    msign = sign_index(moon["sign"])
    tara = tara_bal(m_nak, nak)
    chandra = chandra_house(m_sign, msign)
    rejects = []
    if NAKSHATRAS[nak] in GAND_MOOL:
        rejects.append("gand_mool")
    if tara in TARA_BAD:
        rejects.append("tara_bad")
    if chandra in CHANDRA_BAD:
        rejects.append("chandra_bad")
    lag_score, lag = _lagna_rating(pl)
    score = lag_score + (2 if tara in TARA_GOOD else 0) + (2 if chandra in CHANDRA_GOOD else 0)
    return {"mins": mins, "nak": nak, "pada": pada, "moon_sign": msign, "tara": tara, "chandra": chandra,
            "rejects": rejects, "score": score, "rajyogas": [] if rejects else rajyogas(pl), **lag}


def _rank(w: dict) -> int:
    return w["score"] + (RAJYOG_BONUS if w["rajyogas"] else 0)


def _windows(d: date, p: dict, lat, lon, m_nak, m_sign, positions_fn, rejected: dict) -> List[dict]:
    blocked = _blocked(p, d)
    found = []
    for slot in _slots(p):
        run = []
        t = slot["start"]
        while t + STEP_MIN <= slot["end"]:
            if any(s <= t < e or s < t + STEP_MIN <= e for s, e in blocked):
                run.append(None)
            else:
                m = _moment(d, t, lat, lon, m_nak, m_sign, positions_fn)
                for r in m["rejects"]:
                    rejected[r] = rejected.get(r, 0) + 1
                run.append(None if m["rejects"] else m)
            t += STEP_MIN
        # group consecutive OK moments with the same lagna
        cur = []
        for m in run + [None]:
            if m and cur and m["lagna"] == cur[-1]["lagna"]:
                cur.append(m); continue
            if cur and len(cur) >= 2:        # at least 20 minutes
                best = max(cur, key=lambda x: x["score"])
                # only yogas present through the whole window
                yogas = [y for y in best["rajyogas"] if all(y in m["rajyogas"] for m in cur)]
                found.append({**best, "rajyogas": yogas, "slot": slot["name"], "start": _fmt(cur[0]["mins"]),
                              "end": _fmt(min(cur[-1]["mins"] + STEP_MIN, slot["end"]))})
            cur = [m] if m else []
    # de-duplicate overlapping windows (Abhijit overlaps a Chaughadiya), best first
    found.sort(key=lambda w: -_rank(w))
    keep = []
    for w in found:
        if all(not (_hm(w["start"]) < _hm(k["end"]) and _hm(k["start"]) < _hm(w["end"])) for k in keep):
            keep.append(w)
    return [w for w in keep if w["score"] >= 1][:3]


def build_delivery_date_evidence(mother_dob: str, mother_tob: str, lat: float, lon: float,
                                 start: Optional[date] = None, days: int = WINDOW_DAYS,
                                 panchang_fn: Optional[Callable] = None,
                                 positions_fn: Optional[Callable] = None,
                                 month: Optional[str] = None) -> dict:
    """`month` ("YYYY-MM"): the delivery month the parents chose; see the module docstring."""
    from services.muhurth_engine import _load_rules, _score_and_reasons
    if panchang_fn is None:
        from services.panchang_engine import calculate_panchang as panchang_fn
    if positions_fn is None:
        from full_kundali_api import calculate_planet_positions as positions_fn

    mp = _planets(positions_fn(mother_dob, mother_tob, lat, lon))
    if "Moon" not in mp:
        raise DeliveryDateEvidenceError("mother chart has no Moon")
    m_nak = nakshatra_index(mp["Moon"]["nakshatra"])
    m_sign = sign_index(mp["Moon"]["sign"])
    rules, _ = _load_rules("childbirth")
    start = start or _tomorrow_ist()
    if month:
        first = date.fromisoformat(f"{month}-01")
        if (first + timedelta(days=31)).replace(day=1) <= start:
            month = None                 # the month is over by now (late payment): the usual next 90 days
        else:
            start = max(start, first - timedelta(days=MONTH_LEAD_DAYS))

    out_days = []
    for i in range(days):
        d = start + timedelta(days=i)
        p = panchang_fn(d, lat, lon, "en")
        site_score, site_reasons = _score_and_reasons(p, rules)
        rejected: dict = {}
        wins = _windows(d, p, lat, lon, m_nak, m_sign, positions_fn, rejected)
        site_bad = [r for r in site_reasons if r.endswith("avoided")]
        # Stricter than the website: the avoided tithis are avoided in both pakshas (Krishna Ashtami etc.)
        tithi_bad = ((p["tithi"]["number"] - 1) % 15) + 1 in STRICT_AVOID_TITHIS or p["tithi"]["number"] == 30
        nak_bad = p["nakshatra"]["name"] in rules.get("avoid_nakshatras", [])
        if not wins or tithi_bad or nak_bad:
            status = "avoid"
        elif site_score >= SITE_GOOD_SCORE:
            status = "best"
        else:
            status = "ok"
        out_days.append({
            "date": d.isoformat(), "weekday": p["weekday"], "tithi": p["tithi"]["name"],
            "tithi_number": p["tithi"]["number"], "paksha": p["tithi"]["paksha"],
            "nakshatra": p["nakshatra"]["name"], "yoga": p["yoga"]["name"],
            "site_score": site_score, "site_bad": site_bad, "tithi_bad": tithi_bad, "nak_bad": nak_bad, "status": status, "windows": wins,
            "rejected": rejected, "total": site_score + (_rank(wins[0]) if wins else -99),
        })

    best = sorted([x for x in out_days if x["status"] == "best"], key=lambda x: -x["total"])
    top: list = []

    def _fits(x):
        dx = date.fromisoformat(x["date"])
        return x not in top and all(abs((dx - date.fromisoformat(t["date"])).days) >= TOP_MIN_GAP_DAYS for t in top)

    # one from each month of the window first, so a near due date always gets an option
    for b in range(0, days, 30):
        def in_block(x):
            return b <= (date.fromisoformat(x["date"]) - start).days < b + 30
        block = [x for x in best if in_block(x)] or sorted(
            [x for x in out_days if x["status"] == "ok" and in_block(x)], key=lambda x: -x["total"])
        if block:
            top.append(block[0])
    for x in best:
        if len(top) >= TOP_DATES:
            break
        if _fits(x):
            top.append(x)
    for x in best:
        if len(top) >= TOP_DATES:
            break
        if x not in top:
            top.append(x)
    top.sort(key=lambda x: x["date"])
    if month:
        top = _top_for_month(out_days, month)

    return {
        "product": PRODUCT_SLUG, "mother": {"nakshatra": m_nak, "pada": int(mp["Moon"]["pada"]), "moon_sign": m_sign,
                                            "lagna": sign_index(mp["Lagna"]["sign"]) if "Lagna" in mp else None},
        "start": start.isoformat(), "end": (start + timedelta(days=days - 1)).isoformat(),
        "days": out_days, "top": top, "month": month,
        "counts": {s: sum(1 for x in out_days if x["status"] == s) for s in ("best", "ok", "avoid")},
    }


# ---------------- display helpers (shared by the PDF) ----------------

def nak_name(i: int, lang: str) -> str:
    return NAKSHATRAS_HI[i] if lang == "hi" else NAKSHATRAS[i]


def sign_name(i: int, lang: str) -> str:
    return SIGNS_HI[i] if lang == "hi" else SIGNS[i]


def naamakshar(nak: int, pada: int, lang: str) -> str:
    return (SYLLABLES_HI if lang == "hi" else SYLLABLES)[nak][pada - 1]


def tara_name(t: int, lang: str) -> str:
    return TARA_NAMES[t][1 if lang == "hi" else 0]


def planet_name(p: str, lang: str) -> str:
    return PLANETS_HI.get(p, p) if lang == "hi" else p


def weekday_name(w: str, lang: str) -> str:
    return WEEKDAYS_HI.get(w, w) if lang == "hi" else w
