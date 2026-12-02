from datetime import datetime, timedelta
from extensions import db     
from models import AstroEvent
from services.ekadashi_engine import build_ekadashi_json
from transit_engine import get_transit_events
from services.panchang_engine import calculate_panchang
from services.event_adapters.panchang_adapter import generate_panchang_events


# 🔹 Existing astro detectors
from services.events_engine import (
    find_next_pradosh,
    find_next_sankashti,
    find_next_amavasya,
    find_next_purnima,
    find_next_vinayaka_chaturthi,
    find_next_shivratri,
)

from services.kharmas_engine import get_kharmas_intervals, KHARMAS_NAMES, IST

# 🔹 Adapter (ONLY used in SAVE)
from services.event_adapters.festival_adapter import normalize_event


# =====================================================
# 🔹 GENERATE (RAW ONLY — NO NORMALIZATION HERE)
# =====================================================
def generate_events_for_date(date, lat, lon, language="en"):
    events = []

    def add(e):
        if e:
            events.append(e)

    add(find_next_pradosh(date, lat, lon, language))
    add(find_next_sankashti(date, lat, lon, language))
    add(find_next_amavasya(date, lat, lon, language))
    add(find_next_purnima(date, lat, lon, language))
    add(find_next_vinayaka_chaturthi(date, lat, lon, language))
    add(find_next_shivratri(date, lat, lon, language))

    # 🔥 TRANSIT ADD START

    transits = []

    # 🔥 3-day scan (today + next 2 days)
    for i in range(0, 3):
        check_date = date + timedelta(days=i)
        t = get_transit_events(check_date)
        if t:
            transits.extend(t)

    for t in transits:
        events.append({
            "name_en": t.get("name"),   # keep
            "type": "transit",
            "date": str(t.get("date"))[:10],
            # N3 production-activation fix: this previously stored the
            # WHOLE raw transit dict `t` (including its own nested "meta"
            # key) as this event's meta, one level too deep. The one and
            # only reader anywhere in the codebase --
            # services/personalization_engine.py::get_users_for_transit()
            # -- reads event.meta.get("planet")/.get("rashi") directly, so
            # every transit AstroEvent ever saved silently produced zero
            # personalized recipients (verified against a real,
            # pipeline-generated production row). Storing just the inner
            # {"planet", "rashi"} dict is what that (and only that) reader
            # has always expected.
            "meta": t.get("meta", {})
        })
    # 🔥 TRANSIT ADD END

    # 🔥 EKADASHI ADD (SCAN NEXT DAYS)
    for i in range(0, 3):   # today + next 2 days
        check_date = date + timedelta(days=i)

        ekadashi = build_ekadashi_json(check_date, lat, lon, language)

        if ekadashi:
            events.append({
                "name_en": f"{ekadashi.get('name_en')} Ekadashi",
                "name_hi": f"{ekadashi.get('name_hi')} एकादशी",
                "type": "ekadashi",
                "date": ekadashi.get("vrat_date"),
                "meta": ekadashi
            })

    # Kharmas begins / ends within the same 3-day window as the other scans
    # (today + next 2 days), on the IST civil date of the Sun's ingress.
    events.extend(kharmas_boundary_events(date))

    # 🔥 PANCHANG ADD START (Tithi / Nakshatra / Panchak)
    try:
        panchang_data = calculate_panchang(date, lat, lon, language)
        panchang_events = generate_panchang_events(panchang_data)

        for p in panchang_events:
            events.append({
                "name_en": p.get("name"),
                "type": p.get("type"),
                "date": str(p.get("date"))[:10],
                "meta": p.get("meta")
            })
    except Exception as e:
        print(f"❌ Panchang event generation failed: {str(e)}")
    # 🔥 PANCHANG ADD END

    return events


def kharmas_boundary_events(date, days=3):
    """Raw "Kharmas Begins" / "Kharmas Ends" events whose IST civil date
    falls in [date, date + days). Never raises: a failure only skips them."""
    out = []
    try:
        day = date.date() if hasattr(date, "date") and callable(date.date) else date
        window_start = datetime(day.year, day.month, day.day, tzinfo=IST)
        window_end = window_start + timedelta(days=days)
        # Periods that begin or end inside the window both overlap it.
        for p in get_kharmas_intervals(window_start - timedelta(days=1), window_end + timedelta(days=1)):
            for edge, label_en, label_hi in (("start", "Kharmas Begins", "खरमास आरंभ"),
                                             ("end", "Kharmas Ends", "खरमास समाप्त")):
                moment = p[edge].astimezone(IST)
                if not (window_start <= moment < window_end):
                    continue
                out.append({
                    "name_en": label_en,
                    "name_hi": label_hi,
                    "type": "kharmas",
                    "date": moment.date().isoformat(),
                    "meta": {
                        "kind": p["kind"],
                        "period": KHARMAS_NAMES["en"][p["kind"]],
                        "period_hi": KHARMAS_NAMES["hi"][p["kind"]],
                        "edge": edge,
                        "at": moment.isoformat(),
                        "start": p["start"].astimezone(IST).isoformat(),
                        "end": p["end"].astimezone(IST).isoformat(),
                    },
                })
    except Exception as e:
        print(f"❌ Kharmas event generation failed: {str(e)}")
    return out


# =====================================================
# 🔹 SAVE (NORMALIZE ONLY ONCE HERE)
# =====================================================
def save_events_to_db(events):
    saved_count = 0

    for raw_event in events:

        # 🔥 normalize ONLY ONCE
        event = normalize_event(raw_event)
        if not event:
            continue

        # 🔹 date safety (string)
        event_date = event.get("date")
        if hasattr(event_date, "strftime"):
            event_date = event_date.strftime("%Y-%m-%d")
        else:
            event_date = str(event_date)[:10]

        event_name = event.get("name")
        event_type = event.get("type")

        if not event_name or not event_date:
            continue

        # 🔹 duplicate check
        existing = AstroEvent.query.filter_by(
            name=event_name,
            date=event_date,
            type=event_type
        ).first()

        if existing:
            continue

        # 🔹 meta safety
        meta = event.get("meta") or {}

        if isinstance(meta, dict) and "date" in meta:
            meta["date"] = (
                str(meta["date"])
                .replace("20   026", "2026")
                .replace("20 026", "2026")
                .replace("22026", "2026")
            )

        # 🔹 save
        new_event = AstroEvent(
            name=event_name,
            date=event_date,
            type=event_type,
            priority=event.get("priority", 3),
            notify_before_days=event.get("notify_before_days", 1),
            notify_same_day=event.get("notify_same_day", True),
            meta=meta
        )

        print(f"👉 Saving: {event_name} | {event_date}")

        db.session.add(new_event)
        saved_count += 1

    try:
        db.session.commit()
        print(f"✅ {saved_count} events saved to DB")
    except Exception as e:
        db.session.rollback()
        print(f"❌ DB ERROR: {e}")