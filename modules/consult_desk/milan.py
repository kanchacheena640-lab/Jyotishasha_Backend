"""Kundali Milan for the Consult Desk: two charts, the 36-point ashtakoot and Mangal dosh, all calculated.

No AI here. The points come from the site's own matching engine (modules/love/ashtakoot_love.py).
"""
from __future__ import annotations

from datetime import date

from modules.consult_desk.facts import build_facts
from modules.love.ashtakoot_love import compute_ashtakoot
from modules.love.service_love import normalize_koota_status

# A period id of the boy's chart starts with B and of the girl's with G, so one prompt can hold both.
SIDES = {"boy": "B", "girl": "G"}
TARAS = ("Janma", "Sampat", "Vipat", "Kshema", "Pratyak", "Sadhaka", "Naidhana", "Mitra", "Ati Mitra")
EFFECTIVE = ("Strong", "Partial")


def _values(key: str, k: dict, facts: dict) -> tuple:
    """(boy's value, girl's value) that this koota compares."""
    if key == "varna":
        return k.get("boy_varna"), k.get("girl_varna")
    if key == "tara":  # each one's tara is counted from the other's nakshatra
        return tuple(TARAS[k[f] - 1] if f in k else None for f in ("bride_to_groom_remainder", "groom_to_bride_remainder"))
    if key == "bhakoot":
        return facts["boy"]["moon_sign"], facts["girl"]["moon_sign"]
    field = {"vashya": "group", "yoni": "yoni", "graha_maitri": "lord", "gana": "gana", "nadi": "nadi"}[key]
    return k.get(f"groom_{field}"), k.get(f"bride_{field}")


def _status(k: dict) -> str:
    """pass | partial | fail | dosha | cancelled; less than half the points counts as weak ("fail")."""
    if k.get("cancelled"):
        return "cancelled"
    status = normalize_koota_status(k)
    return "fail" if status == "partial" and k["score"] * 2 < k["max"] else status


def _match(facts: dict) -> dict:
    result = compute_ashtakoot(bride_moon=facts["girl"]["moon"], groom_moon=facts["boy"]["moon"])
    if result["invalid_kootas"]:
        raise ValueError("ashtakoot could not be calculated")
    kootas = []
    for key, k in result["kootas"].items():
        boy, girl = _values(key, k, facts)
        kootas.append({"key": key, "boy": boy, "girl": girl, "score": k["score"], "max": k["max"],
                       "status": _status(k)})
    mars = {side: facts[side]["mangal"]["strength"] in EFFECTIVE for side in SIDES}
    return {
        "total": result["total_score"], "max": 36, "kootas": kootas,
        # Points that count only because a Nadi or Bhakoot dosh is cancelled; some software leaves them out.
        "cancelled_points": sum(k["score"] for k in kootas if k["status"] == "cancelled"),
        "mangal": {"boy": facts["boy"]["mangal"], "girl": facts["girl"]["mangal"],
                   "result": "none" if not any(mars.values()) else "both" if all(mars.values()) else "one_sided"},
    }


def _prefix_ids(facts: dict, prefix: str) -> None:
    for rows in (facts["dasha"]["antardashas"], facts["dasha"]["pratyantars"], facts["transits"]["stays"]):
        for row in rows:
            row["id"] = prefix + row["id"]


def build_milan(boy: dict, girl: dict, topic: str = "marriage", today: date | None = None,
                more_topics: tuple = ()) -> dict:
    """{boy, girl, match}: two build_facts results and the matching. Raises BirthTimezoneError on bad birth data."""
    facts = {side: build_facts(birth, topic, today, more_topics) for side, birth in (("boy", boy), ("girl", girl))}
    for side, prefix in SIDES.items():
        _prefix_ids(facts[side], prefix)
    return {**facts, "topic": topic, "today": facts["boy"]["today"], "match": _match(facts)}
