"""First reading of the chart by fixed rules, before any question. No AI.

Each life area gets points from the running dasha lords, the slow transits and
the birth chart. The same scoring is repeated at every later dasha or transit
change, which is how "until when" is found. Texts are Hinglish: only the
owner reads them, on the Consult Desk.
"""
from __future__ import annotations

from datetime import date, timedelta

from modules.consult_desk.facts import _d, dmy, pratyantars
from modules.payments.spouse_evidence import aspect_targets, house_of_sign

LOOK_AHEAD_DAYS = 730
ISSUE, GOOD = -2.0, 2.0
STRONG_ISSUE = -4.0
HARD_HOUSES = (6, 8, 12)
MALEFICS = ("Sun", "Mars", "Saturn", "Rahu", "Ketu")

PLANETS = {"Sun": "Surya", "Moon": "Chandra", "Mars": "Mangal", "Mercury": "Budh", "Jupiter": "Guru",
           "Venus": "Shukra", "Saturn": "Shani", "Rahu": "Rahu", "Ketu": "Ketu"}
SIGNS = {"Aries": "Mesh", "Taurus": "Vrishabh", "Gemini": "Mithun", "Cancer": "Kark", "Leo": "Singh", "Virgo": "Kanya",
         "Libra": "Tula", "Scorpio": "Vrishchik", "Sagittarius": "Dhanu", "Capricorn": "Makar", "Aquarius": "Kumbh",
         "Pisces": "Meen"}

# One D1 house per area. "en" is what the AI is told; "ask" is put to the client.
AREAS = {
    "health": {"house": 1, "label": "Sehat aur mann", "en": "health and state of mind",
               "issue": "Thakan, chinta, neend ya mann ka bhaaripan. Faisle lene me uljhan ho sakti hai.",
               "good": "Mann aur sharir saath de rahe hain, naya kaam shuru karne ki himmat rahegi.",
               "ask": "Kya aajkal thakan, chinta ya mann bhaari rehne ki baat hai?"},
    "money": {"house": 2, "label": "Paisa aur parivar", "en": "savings and family matters",
              "issue": "Bachat tikne me dikkat, paisa atakna ya ghar me baaton ko lekar tanav.",
              "good": "Paisa jodne aur parivar ka saath milne ka samay.",
              "ask": "Kya paisa ruk nahi raha, ya kahin atka hua hai?"},
    "home": {"house": 4, "label": "Ghar, maa, property", "en": "home, mother and property",
             "issue": "Ghar me ashanti, maa ki chinta, makaan ya gaadi ke kaam me der.",
             "good": "Ghar, property ya gaadi ke kaam aage badh sakte hain.",
             "ask": "Kya ghar ka mahaul, maa ki sehat ya makaan ka koi kaam pareshan kar raha hai?"},
    "children": {"house": 5, "label": "Santan, padhai, prem", "en": "children, studies and romance",
                 "issue": "Bachchon ya padhai ki chinta, prem me doori, ya jaldbaazi me galat faisla.",
                 "good": "Padhai, santan aur prem ke mamle me achchhi khabar ka samay.",
                 "ask": "Kya bachchon, padhai ya prem ke mamle me koi chinta chal rahi hai?"},
    "marriage": {"house": 7, "label": "Shaadi aur partnership", "en": "marriage and partnership",
                 "issue": "Jeevansaathi ya partner se doori, rishte ki baat me der ya anban.",
                 "good": "Rishta pakka hone ya jeevansaathi se taalmel badhne ka samay.",
                 "ask": "Kya jeevansaathi, rishte ya partner ke saath anban ya der chal rahi hai?"},
    "luck": {"house": 9, "label": "Bhagya aur pita", "en": "luck, father and higher guidance",
             "issue": "Bante kaam aakhri samay par rukna, pita ya guru ki chinta.",
             "good": "Bhagya ka saath, badon ka sahyog aur yatra se laabh.",
             "ask": "Kya kaam bante bante ruk jaate hain, ya pita ko lekar chinta hai?"},
    "career": {"house": 10, "label": "Kaam aur career", "en": "work and career",
               "issue": "Kaam ka dabav, mehnat ka shrey na milna, ya naukri aur jagah badalne ki baat.",
               "good": "Kaam me tarakki, nayi zimmedari ya naam milne ka samay.",
               "ask": "Kya kaam me dabav hai, ya naukri badalne ki baat chal rahi hai?"},
    "income": {"house": 11, "label": "Aamdani aur laabh", "en": "income and gains",
               "issue": "Aamdani ghatna ya der se aana, dosto ya jaan-pehchan se ummeed tootna.",
               "good": "Aamdani badhne aur purani ichchha poori hone ka samay.",
               "ask": "Kya aamdani kam hui hai ya payment der se aa rahi hai?"},
    "debts": {"house": 6, "label": "Karz, vivaad, rog", "en": "debts, disputes and routine illness",
              "issue": "Karz ka dabav, virodhi, jhagda ya chhoti bimari baar baar aana.",
              "good": "Virodhiyon par jeet, karz utarne aur mukable me safalta ka samay.",
              "ask": "Kya karz, kisi se vivaad ya baar baar bimari ki samasya hai?"},
    "obstacles": {"house": 8, "label": "Achanak rukavat", "en": "sudden obstacles and hidden matters",
                  "issue": "Achanak badlav, chhupi pareshani, sasural ya virasat ka mamla, gaadi me savdhani.",
                  "good": "Purani uljhan sulajhne ka samay.",
                  "ask": "Kya haal me koi achanak jhatka ya badlav aaya hai?"},
    "expenses": {"house": 12, "label": "Kharch, neend, doori", "en": "expenses, sleep and distance or foreign travel",
                 "issue": "Kharch aamdani se zyada, neend kharab, ya ghar se door jaana.",
                 "good": "Videsh ya door ke kaam se fayda, kharch sahi jagah par.",
                 "ask": "Kya kharch badh gaya hai, neend kharab hai, ya ghar se door jaana pada hai?"},
}


def _by_name(facts: dict) -> dict:
    return {p["name"]: p for p in facts["planets"]}


def _houses(nums: list) -> str:
    return " aur ".join(map(str, nums)) + (" bhav" if nums else "")


def planet_condition(p: dict, planets: dict, houses: list) -> tuple:
    """(points, words) for a planet in the birth chart. Rahu and Ketu borrow from their sign lord."""
    points, words = 0.0, []
    if p["dignity"] == "EXALTED":
        points += 2; words.append("uchch ka")
    elif p["dignity"] == "OWN":
        points += 2; words.append("apni rashi me")
    elif p["dignity"] == "DEBILITATED":
        points -= 2; words.append("neech ka")
    if p["house"] in HARD_HOUSES:
        if not (p["house"] == 6 and p["name"] in MALEFICS):
            points -= 1
        words.append(f"{p['house']} bhav me")
    elif not (p["house"] == 3 and p["name"] not in MALEFICS):
        points += 1
    if p["combust"]:
        points -= 1; words.append("ast")
    if p["vargottama"]:
        points += 1; words.append("vargottam")
    if p["name"] in ("Rahu", "Ketu"):
        lord = planets[houses[p["house"] - 1]["lord"]]
        points += {"EXALTED": 1, "OWN": 1, "DEBILITATED": -1}.get(lord["dignity"], 0)
        if lord["house"] in HARD_HOUSES:
            points -= 1
            words.append(f"uska swami {PLANETS[lord['name']]} {lord['house']} bhav me")
    return points, words


def _at(rows: list, day: date, inclusive_end: bool) -> list:
    return [r for r in rows if _d(r["start"]) <= day and (day <= _d(r["end"]) if inclusive_end else day < _d(r["end"]))]


def _running(facts: dict, day: date) -> list:
    """[(role, planet, weight, end date)] of the dasha lords on that day."""
    row = _at(facts["dasha"]["antardashas"], day, False)
    if not row:
        return []
    ad = row[0]
    now = facts["dasha"]["current"]
    md_end = now["mahadasha_end"] if now and ad["mahadasha"] == now["mahadasha"] else ad["end"]
    pd = _at(pratyantars(ad["antardasha"], ad["start"], ad["end"]), day, False)
    out = [("mahadasha", ad["mahadasha"], 2.0, md_end), ("antardasha", ad["antardasha"], 3.0, ad["end"])]
    if pd:
        out.append(("pratyantar", pd[0]["planet"], 1.0, pd[0]["end"]))
    return out


def evaluate(facts: dict, day: date) -> dict:
    """area -> {"score", "signals": [{points, text, end, rule}]} on a given day."""
    planets, houses = _by_name(facts), facts["houses"]
    lagna, moon = facts["lagna"]["sign"], facts["moon_sign"]
    trines = {houses[h - 1]["lord"] for h in (1, 5, 9)}
    stays = {s["planet"]: s for s in _at(facts["transits"]["stays"], day, True)}
    out = {}
    for key, area in AREAS.items():
        h, signals = area["house"], []

        def add(rule: str, points: float, text: str, end: str | None = None) -> None:
            if points:
                signals.append({"points": points, "text": text, "end": end, "rule": ("+" if points > 0 else "-") + rule})

        # 1. Dasha lords that own or sit in the house.
        for role, name, weight, end in _running(facts, day):
            p = planets[name]
            links = ([f"{h} bhav ka swami"] if h in p["lord_of"] else []) + ([f"{h} bhav me baitha"] if p["house"] == h else [])
            if not links:
                continue
            cond, words = planet_condition(p, planets, houses)
            if cond >= 2:
                share = 1.0
            elif cond < 0:
                share = -1.0
            else:
                share = 0.5
                if name in MALEFICS and p["house"] == h and h not in p["lord_of"]:
                    share = -0.5
                elif set(p["lord_of"]) & set(HARD_HOUSES) and name not in trines:
                    share = -0.5
            if h in HARD_HOUSES:  # these houses bring their trouble up unless the planet is strong
                share = -1.0 if share < 1.0 else 0.5 if h == 6 else -0.5
            extra = [w for w in words if w != f"{h} bhav me"]
            add(f"{role}.{name}.{'lord' if h in p['lord_of'] else 'in'}", weight * share,
                f"{PLANETS[name]} {role}: {', '.join(links + extra)}", end)

        # 2. Slow transits, counted from the lagna.
        for name, stay in stays.items():
            at = house_of_sign(lagna, stay["sign"])
            where = f"{PLANETS[name]} gochar {SIGNS[stay['sign']]} me"
            if at == h:
                if name == "Jupiter":
                    add("transit.Jupiter.in", -0.5 if h in HARD_HOUSES else 2.0, f"{where}, {h} bhav me", stay["end"])
                elif name == "Saturn":
                    add("transit.Saturn.in", 2.0 if h in (6, 11) else -2.0, f"{where}, {h} bhav me", stay["end"])
                else:
                    add(f"transit.{name}.in", 1.0 if h in (6, 10, 11) else -1.5, f"{where}, {h} bhav me", stay["end"])
            elif name in ("Jupiter", "Saturn") and h in aspect_targets(name, at):
                add(f"transit.{name}.aspect", 1.5 if name == "Jupiter" else -1.0, f"{where}, {h} bhav par drishti", stay["end"])

        # 3. Saturn from the Moon: sade sati and dhaiya.
        if "Saturn" in stays:
            stay = stays["Saturn"]
            from_moon = house_of_sign(moon, stay["sign"])
            phase = {12: "pehla", 1: "doosra", 2: "teesra"}.get(from_moon)
            if phase and key == "health":
                add(f"sadesati.{from_moon}", -3.0, f"Sade sati ka {phase} charan", stay["end"])
            if from_moon == 4 and key in ("home", "health"):
                add("dhaiya.4", -1.5, "Shani ki dhaiya, Chandra se 4 bhav", stay["end"])
            if from_moon == 8 and key in ("obstacles", "health"):
                add("dhaiya.8", -1.5, "Shani ki dhaiya, Chandra se 8 bhav", stay["end"])

        # 4. The house itself in the birth chart.
        lord = planets[houses[h - 1]["lord"]]
        cond, words = planet_condition(lord, planets, houses)
        if h not in HARD_HOUSES and (cond >= 2 or cond < 0):
            add("birth.lord", 1.0 if cond >= 2 else -1.0,
                f"Janm kundali: {h} bhav ka swami {PLANETS[lord['name']]} " + (", ".join(words) or "achchhe bhav me"))
        signals.sort(key=lambda s: -abs(s["points"]))
        out[key] = {"score": round(sum(s["points"] for s in signals), 2), "signals": signals}
    return out


def _status(row: dict) -> str:
    """The birth chart alone never makes a present issue or a present good time."""
    if row["score"] <= ISSUE and any(s["end"] and s["points"] < 0 for s in row["signals"]):
        return "issue"
    if row["score"] >= GOOD and any(s["end"] and s["points"] > 0 for s in row["signals"]):
        return "good"
    return "mixed"


def _changes(facts: dict, today: date) -> list:
    """Later days on which a dasha or slow transit changes, with the big changes named."""
    # Never look past the first slow planet whose listed stays run out.
    last = {}
    for s in facts["transits"]["stays"]:
        last[s["planet"]] = max(last.get(s["planet"], ""), s["end"])
    horizon = min([today + timedelta(days=LOOK_AHEAD_DAYS)] + [_d(e) for e in last.values()])
    days: dict = {}
    for a in facts["dasha"]["antardashas"]:
        if today < _d(a["start"]) <= horizon:
            days.setdefault(a["start"], []).append(f"{PLANETS[a['mahadasha']]} / {PLANETS[a['antardasha']]} dasha shuru")
        if _d(a["end"]) > today and _d(a["start"]) <= horizon:
            for p in pratyantars(a["antardasha"], a["start"], a["end"]):
                if today < _d(p["start"]) <= horizon:
                    days.setdefault(p["start"], [])
    for s in facts["transits"]["stays"]:
        if today < _d(s["start"]) <= horizon:
            days.setdefault(s["start"], []).append(
                f"{PLANETS[s['planet']]} {SIGNS[s['sign']]} me, lagna se {s['house_from_lagna']} bhav")
    return sorted(days.items())


def build_summary(facts: dict) -> dict:
    today = _d(facts["today"])
    now = evaluate(facts, today)
    status = {k: _status(v) for k, v in now.items()}
    changes = _changes(facts, today)
    later = [(day, names, {k: _status(v) for k, v in evaluate(facts, _d(day)).items()}) for day, names in changes]

    def row(key: str, kind: str) -> dict:
        side = -1 if kind == "issue" else 1
        change = next((day for day, _, st in later if st[key] != kind), None)
        signals = now[key]["signals"]
        return {
            "id": key, "label": AREAS[key]["label"], "text": AREAS[key][kind], "ask": AREAS[key]["ask"],
            "strong": abs(now[key]["score"]) >= abs(STRONG_ISSUE),
            "until": dmy(change) if change else None,
            "why": [s["text"] + (f" ({dmy(s['end'])} tak)" if s["end"] else "") for s in signals if s["points"] * side > 0][:4],
            "against": [s["text"] for s in signals if s["points"] * side < 0][:2],
            "rules": [s["rule"] for s in signals],
        }

    order = sorted(now, key=lambda k: now[k]["score"])
    upcoming, before = [], status
    for day, names, st in later:
        if names:
            moved = [k for k in AREAS if st[k] != before[k]]
            better = [AREAS[k]["label"] for k in moved if st[k] == "good" or before[k] == "issue"]
            harder = [AREAS[k]["label"] for k in moved if st[k] == "issue"]
            upcoming.append({"date": dmy(day), "what": "; ".join(names), "better": better, "harder": harder})
            before = st

    dasha = [{"role": role, "planet": PLANETS[name], "end": dmy(end), "house": _by_name(facts)[name]["house"],
              "lord_of": _by_name(facts)[name]["lord_of"]} for role, name, _, end in _running(facts, today)]
    return {
        "dasha": dasha,
        "issues": [row(k, "issue") for k in order if status[k] == "issue"],
        "good": [row(k, "good") for k in reversed(order) if status[k] == "good"],
        "mixed": [AREAS[k]["label"] for k in AREAS if status[k] == "mixed"],
        "upcoming": upcoming[:6],
    }


def summary_for_prompt(summary: dict, checks: list) -> str:
    """What the astrologer has already seen and marked with the client, for the AI."""
    lines = ["FIRST READING BY FIXED RULES (already shown to the astrologer; the facts above decide if they disagree)"]
    for kind, title in (("issues", "Under pressure now"), ("good", "Supported now")):
        names = ", ".join(AREAS[r["id"]]["en"] for r in summary[kind])
        lines.append(f"- {title}: {names or 'nothing clear'}")
    answers = {c["id"]: c["answer"] for c in checks}
    for kind, state in (("issues", "trouble"), ("good", "support")):
        lines += [f"- Checked with the client: {state} in {AREAS[r['id']]['en']} is {'true' if answers[r['id']] == 'yes' else 'not true'}"
                  for r in summary[kind] if r["id"] in answers]
    return "\n".join(lines)
