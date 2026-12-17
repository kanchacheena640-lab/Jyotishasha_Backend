"""Personal purchase muhurat (by the buyer's Kundali): deterministic evidence.

Input is only the buyer's birth date, time and place. For the next N days we:
1. score each day with the same muhurat rules the website shows for that activity (rules/<activity>.json),
2. look inside the day's auspicious Chaughadiya slots + Abhijit (Rahu Kaal, Gulika, Yamaganda and Bhadra
   removed) every 10 minutes and keep moments where the buyer's Tara bal is not Vipat/Pratyari/Vadha and
   the Chandra bal is not 4th/8th/12th,
3. give a small bonus to the lagna type the activity prefers (movable lagna for a vehicle).

Every fact in the report is computed here; no AI text is involved. Shares helpers with the delivery
date report (delivery_date_evidence).
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Callable, List, Optional

from modules.payments.baby_kundali_evidence import (
    CHANDRA_BAD, CHANDRA_GOOD, TARA_BAD, TARA_GOOD, chandra_house, nakshatra_index, sign_index, tara_bal,
)
from modules.payments.delivery_date_evidence import STEP_MIN, _blocked, _fmt, _hm, _planets, _slots

MOVABLE = {0, 3, 6, 9}      # Aries, Cancer, Libra, Capricorn (chara)
FIXED = {1, 4, 7, 10}       # Taurus, Leo, Scorpio, Aquarius (sthir)

# activity -> (product slug, rules file, window days, preferred lagna set, lagna kind)
ACTIVITIES = {
    "vehicle": ("vehicle_purchase_muhurat_report", "vehicle", 60, MOVABLE, "movable"),
    "property": ("property_purchase_muhurat_report", "property", 60, FIXED, "fixed"),
    # internal only (bonus dates inside the property report, not products)
    "bhoomi_pujan": (None, "bhoomi_pujan", 120, FIXED, "fixed"),
    "grah_pravesh": (None, "grah_pravesh", 120, FIXED, "fixed"),
}
# product slug -> activity (used by order validation and tasks.py routing)
PRODUCT_ACTIVITIES = {v[0]: k for k, v in ACTIVITIES.items() if v[0]}
# Kharmas (Sun in Sagittarius/Pisces) and Panchak (Moon in Aquarius/Pisces) are marked for home/land work:
# such a day is never "best", and the top dates prefer days without them.
SEASON_CHECK = {"property", "bhoomi_pujan", "grah_pravesh"}
KHARMAS_SUN_SIGNS = {8, 11}
PANCHAK_MOON_SIGNS = {10, 11}
REGISTRY_HOURS = (10 * 60, 17 * 60 + 30)   # registry offices: sign inside working hours
BONUS_DATES = 3
SITE_GOOD_SCORE = 4
TOP_DATES = 5
TOP_MIN_GAP_DAYS = 3


class PersonalMuhuratError(Exception):
    pass


def _tithi_bad(n: int, avoid) -> bool:
    """Avoided tithi in either paksha (Krishna Ashtami = 23 counts as Ashtami); 15/30 only as listed."""
    avoid = set(avoid or [])
    return n in avoid or (n > 15 and n != 30 and (n - 15) in avoid)


def _moment(d: date, mins: int, lat, lon, b_nak: int, b_sign: int, preferred: set, positions_fn) -> dict:
    pl = _planets(positions_fn(d.isoformat(), _fmt(mins), lat, lon))
    moon = pl["Moon"]
    nak = nakshatra_index(moon["nakshatra"])
    msign = sign_index(moon["sign"])
    lagna = sign_index(pl["Lagna"]["sign"])
    tara = tara_bal(b_nak, nak)
    chandra = chandra_house(b_sign, msign)
    rejects = []
    if tara in TARA_BAD:
        rejects.append("tara_bad")
    if chandra in CHANDRA_BAD:
        rejects.append("chandra_bad")
    lagna_ok = lagna in preferred
    score = (2 if tara in TARA_GOOD else 0) + (2 if chandra in CHANDRA_GOOD else 0) + (1 if lagna_ok else 0)
    return {"mins": mins, "nak": nak, "moon_sign": msign, "lagna": lagna, "lagna_ok": lagna_ok,
            "tara": tara, "chandra": chandra, "rejects": rejects, "score": score}


def _windows(d, p, lat, lon, b_nak, b_sign, preferred, positions_fn, rejected) -> List[dict]:
    blocked = _blocked(p, d)
    found = []
    for slot in _slots(p):
        run = []
        t = slot["start"]
        while t + STEP_MIN <= slot["end"]:
            if any(s <= t < e or s < t + STEP_MIN <= e for s, e in blocked):
                run.append(None)
            else:
                m = _moment(d, t, lat, lon, b_nak, b_sign, preferred, positions_fn)
                for r in m["rejects"]:
                    rejected[r] = rejected.get(r, 0) + 1
                run.append(None if m["rejects"] else m)
            t += STEP_MIN
        cur = []
        for m in run + [None]:
            if m and cur and m["lagna"] == cur[-1]["lagna"]:
                cur.append(m)
                continue
            if cur and len(cur) >= 2:        # at least 20 minutes
                best = max(cur, key=lambda x: x["score"])
                found.append({**best, "slot": slot["name"], "start": _fmt(cur[0]["mins"]),
                              "end": _fmt(min(cur[-1]["mins"] + STEP_MIN, slot["end"]))})
            cur = [m] if m else []
    found.sort(key=lambda w: (-w["score"], w["start"]))
    keep = []
    for w in found:
        if all(not (_hm(w["start"]) < _hm(k["end"]) and _hm(k["start"]) < _hm(w["end"])) for k in keep):
            keep.append(w)
    return keep[:3]


def _in_hours(w: dict) -> bool:
    return REGISTRY_HOURS[0] <= _hm(w["start"]) and _hm(w["end"]) <= REGISTRY_HOURS[1]


def _plan(out_days: list, top: list) -> dict:
    """Token/bayana -> registry -> possession, each on its own good day (registry inside office hours)."""
    def clean(x):
        return not (x["kharmas"] or x["panchak"])

    cands = [x for x in top if any(_in_hours(w) for w in x["windows"])]
    cands.sort(key=lambda x: (not clean(x), -x["total"]))
    if not cands:
        cands = sorted([x for x in out_days if x["status"] != "avoid" and any(_in_hours(w) for w in x["windows"])],
                       key=lambda x: (not clean(x), -x["total"]))
    if not cands:
        return {}
    reg = cands[0]
    reg_w = max((w for w in reg["windows"] if _in_hours(w)), key=lambda w: w["score"])
    good = [x for x in out_days if x["status"] != "avoid"]

    def pick(pool):
        pool = sorted(pool, key=lambda x: (not clean(x), x["date"]))
        return pool[0] if pool else None

    token = pick([x for x in good if x["date"] < reg["date"]])
    poss = pick([x for x in good if x["date"] > reg["date"]])
    view = lambda x, w=None: x and {"date": x["date"], "weekday": x["weekday"], "window": w or x["windows"][0],
                                    "kharmas": x["kharmas"], "panchak": x["panchak"]}
    return {"token": view(token), "registry": view(reg, reg_w), "possession": view(poss)}


def build_personal_muhurat_evidence(activity: str, dob: str, tob: str, lat: float, lon: float,
                                    start: Optional[date] = None, days: Optional[int] = None,
                                    panchang_fn: Optional[Callable] = None,
                                    positions_fn: Optional[Callable] = None) -> dict:
    if activity not in ACTIVITIES:
        raise PersonalMuhuratError(f"unsupported activity {activity!r}")
    slug, rules_name, default_days, preferred, lagna_kind = ACTIVITIES[activity]
    days = days or default_days
    from services.muhurth_engine import _load_rules, _score_and_reasons
    if panchang_fn is None:
        from services.panchang_engine import calculate_panchang as panchang_fn
    if positions_fn is None:
        from full_kundali_api import calculate_planet_positions as positions_fn

    bp = _planets(positions_fn(dob, tob, lat, lon))
    if "Moon" not in bp:
        raise PersonalMuhuratError("chart has no Moon")
    b_nak = nakshatra_index(bp["Moon"]["nakshatra"])
    b_sign = sign_index(bp["Moon"]["sign"])
    rules, _ = _load_rules(rules_name)
    start = start or (datetime.utcnow() + timedelta(hours=5, minutes=30)).date() + timedelta(days=1)

    out_days = []
    for i in range(days):
        d = start + timedelta(days=i)
        p = panchang_fn(d, lat, lon, "en")
        site_score, _ = _score_and_reasons(p, rules)
        rejected: dict = {}
        wins = _windows(d, p, lat, lon, b_nak, b_sign, preferred, positions_fn, rejected)
        tithi_bad = _tithi_bad(p["tithi"]["number"], rules.get("avoid_tithis"))
        nak_bad = p["nakshatra"]["name"] in rules.get("avoid_nakshatras", [])
        day_bad = p["weekday"] in rules.get("avoid_weekdays", [])
        kharmas = panchak = False
        if activity in SEASON_CHECK:
            noon = _planets(positions_fn(d.isoformat(), "12:00", lat, lon))
            kharmas = sign_index(noon["Sun"]["sign"]) in KHARMAS_SUN_SIGNS
            panchak = sign_index(noon["Moon"]["sign"]) in PANCHAK_MOON_SIGNS
        if not wins or tithi_bad or nak_bad or day_bad:
            status = "avoid"
        elif site_score >= SITE_GOOD_SCORE and not (kharmas or panchak):
            status = "best"
        else:
            status = "ok"
        out_days.append({
            "date": d.isoformat(), "weekday": p["weekday"], "tithi": p["tithi"]["name"],
            "tithi_number": p["tithi"]["number"], "nakshatra": p["nakshatra"]["name"],
            "site_score": site_score, "tithi_bad": tithi_bad, "nak_bad": nak_bad, "day_bad": day_bad,
            "status": status, "windows": wins, "rejected": rejected, "kharmas": kharmas, "panchak": panchak,
            "total": site_score + (wins[0]["score"] if wins else -99) - (2 if kharmas or panchak else 0),
        })

    best = sorted([x for x in out_days if x["status"] == "best"], key=lambda x: -x["total"])
    top: list = []
    # one from each 30-day block first, so a near date always gets an option
    for b in range(0, days, 30):
        def in_block(x, b=b):
            return b <= (date.fromisoformat(x["date"]) - start).days < b + 30
        block = [x for x in best if in_block(x)] or sorted(
            [x for x in out_days if x["status"] == "ok" and in_block(x)], key=lambda x: -x["total"])
        if block:
            top.append(block[0])
    for x in best:
        if len(top) >= TOP_DATES:
            break
        dx = date.fromisoformat(x["date"])
        if x not in top and all(abs((dx - date.fromisoformat(t["date"])).days) >= TOP_MIN_GAP_DAYS for t in top):
            top.append(x)
    for x in best:
        if len(top) >= TOP_DATES:
            break
        if x not in top:
            top.append(x)
    # few "best" days (e.g. Kharmas): fill with "ok" days, cleaner and higher scored first
    oks = sorted([x for x in out_days if x["status"] == "ok"],
                 key=lambda x: (x.get("kharmas") or x.get("panchak"), -x["total"]))
    for x in oks:
        if len(top) >= TOP_DATES:
            break
        dx = date.fromisoformat(x["date"])
        if x not in top and all(abs((dx - date.fromisoformat(t["date"])).days) >= TOP_MIN_GAP_DAYS for t in top):
            top.append(x)
    top.sort(key=lambda x: x["date"])

    extra = {}
    if activity == "property":
        extra["plan"] = _plan(out_days, top)
        for bonus in ("bhoomi_pujan", "grah_pravesh"):
            reg = (extra["plan"].get("registry") or {}).get("date")
            bstart = date.fromisoformat(reg) + timedelta(days=1) if reg else start
            bev = build_personal_muhurat_evidence(bonus, dob, tob, lat, lon, start=bstart,
                                                  panchang_fn=panchang_fn, positions_fn=positions_fn)
            good = sorted([x for x in bev["days"] if x["status"] == "best"], key=lambda x: -x["total"])
            good = good or sorted([x for x in bev["days"] if x["status"] == "ok"], key=lambda x: -x["total"])
            pick: list = []
            for x in good:          # spread out: at least 10 days apart
                dx = date.fromisoformat(x["date"])
                if all(abs((dx - date.fromisoformat(t["date"])).days) >= 10 for t in pick):
                    pick.append(x)
                if len(pick) >= BONUS_DATES:
                    break
            extra[bonus] = sorted(pick, key=lambda x: x["date"])

    return {**extra,
        "product": slug, "activity": activity, "lagna_kind": lagna_kind,
        "person": {"nakshatra": b_nak, "pada": int(bp["Moon"]["pada"]), "moon_sign": b_sign},
        "start": start.isoformat(), "end": (start + timedelta(days=days - 1)).isoformat(), "window_days": days,
        "days": out_days, "top": top,
        "counts": {s: sum(1 for x in out_days if x["status"] == s) for s in ("best", "ok", "avoid")},
    }
