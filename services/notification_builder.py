import os
from services.personalization_engine import (
    get_users_for_transit,
    get_users_for_dasha_change,
    get_current_dasha_users
)
from services.relative_day import get_relative_day, TODAY, TOMORROW
from services import push_texts
from services.card_service import build_good_morning_card
from datetime import datetime, timedelta
from models import AstroEvent
from modules.inner_sky.member import member_profiles
from services.relative_day import IST

# Vrats with their own page in the app (data.screen); older apps ignore the key and open the generic event page.
_SCREENS = ("ekadashi", "pradosh", "kharmas")

# ---------------------------------------------------------------------------
# N3 -- Personalized Planetary Transit content.
#
# Source of truth for every value below (do not hand-edit without re-checking
# the source): planet slugs, house-ordinal strings and the
# "{slug}-in-{ordinal}-house" URL formula are the EXACT conventions verified
# against jyotishasha-frontend/lib/planetInHouse/*/skeleton.ts (PLANET_SLUG/
# PLANET_EN/PLANET_HI, identical across all 9 planet directories) and
# lib/planetInHouse/houseData.ts (ORDINALS, HOUSE_LABELS). Reusing these
# verbatim is what guarantees the constructed URL always resolves to a real,
# existing article, and that the push copy's house wording matches the
# article it links to.
# ---------------------------------------------------------------------------
SITE_URL = "https://www.jyotishasha.com"

_HOUSE_ORDINALS = [
    "1st", "2nd", "3rd", "4th", "5th", "6th",
    "7th", "8th", "9th", "10th", "11th", "12th",
]

_HOUSE_LABEL_HI = [
    "प्रथम भाव", "द्वितीय भाव", "तृतीय भाव", "चतुर्थ भाव",
    "पंचम भाव", "षष्ठ भाव", "सप्तम भाव", "अष्टम भाव",
    "नवम भाव", "दशम भाव", "एकादश भाव", "द्वादश भाव",
]

_PLANET_HI = {
    "Sun": "सूर्य", "Moon": "चंद्र", "Mars": "मंगल", "Mercury": "बुध",
    "Jupiter": "बृहस्पति", "Venus": "शुक्र", "Saturn": "शनि",
    "Rahu": "राहु", "Ketu": "केतु",
}


def _planet_in_house_url(planet: str, house: int, lang: str) -> str | None:
    """
    Deterministic Planet-in-House article URL, matching the website's own
    slug formula exactly (`${planetSlug}-in-${ordinal}-house`). Returns None
    for an out-of-range house or unrecognized planet rather than guessing a
    URL that might not exist.
    """
    if not planet or not (1 <= house <= 12):
        return None

    planet_slug = planet.strip().lower()
    if planet_slug not in {p.lower() for p in _PLANET_HI}:
        return None

    slug = f"{planet_slug}-in-{_HOUSE_ORDINALS[house - 1]}-house"
    prefix = "/hi" if lang == "hi" else ""
    return f"{SITE_URL}{prefix}/planet-in-house/{slug}"


def build_transit_content(planet: str, house: int, lang: str):
    """
    The single place that turns a personalized (planet, house) transit
    result into T-1 notification title/body/url -- shared by both the
    Bell/push content below and any future caller, the same pattern
    build_event_content()/build_panchang_content() already establish.

    This is NOT a fully personalized prediction -- the destination article
    is generic Planet-in-House educational content. The personalization is
    solely which house applies to this user's own natal chart; the copy
    below is careful to only ever claim that (WHAT transits, WHERE in this
    user's chart, WHY to look), never a specific outcome.

    `lang` must already be resolved to "en" or "hi" by the caller (see
    get_user_notifications() below) -- this function does no further
    fallback/guessing, matching every other content builder in this file.
    """
    if lang == "hi":
        planet_label = _PLANET_HI.get(planet, planet)
        house_label = _HOUSE_LABEL_HI[house - 1]
        title = f"{planet_label} कल आपके {house_label} में प्रवेश करेगा"
        body = f"यह गोचर आपके {house_label} को प्रभावित करेगा। पूरी जानकारी के लिए टैप करें।"
    else:
        house_label = f"{_HOUSE_ORDINALS[house - 1]} House"
        title = f"{planet} Transit Tomorrow: {house_label}"
        body = f"{planet} moves into your {house_label} tomorrow. Tap to see what this means for you."

    return {
        "title": title,
        "body": body,
        "url": _planet_in_house_url(planet, house, lang),
    }


def build_event_content(event, lang="en"):
    """
    The single place that turns a vrat/festival AstroEvent into
    notification title/body/data -- used for both the personalized Bell
    (get_user_notifications' EVENT section) and the Step 5A topic
    broadcast (event_scheduler.py), so both always say the same thing.
    Not user-specific: same event and language always produce the same content.

    Today/Tomorrow/Yesterday wording comes from relative_day.py -- the
    one place that compares event.date to "now" -- never hand-rolled
    here, which is what previously let this text disagree with
    card_service's Event Detail wording for the same event.
    """
    event_type = getattr(event, "type", None)
    event_name = getattr(event, "name", None)
    event_id = getattr(event, "id", None)
    event_date = getattr(event, "date", None)

    if event_type not in ["vrat", "festival"] or not event_id:
        return None

    name_lower = (event_name or "").lower()
    screen = next((k for k in _SCREENS if k in name_lower), None)
    title, body = push_texts.event_text(event_name, get_relative_day(event_date), screen, lang)

    return {
        "title": title,
        "body": body,
        "data": {
            "type": "event",
            "event_id": str(event_id),
            **({"screen": screen} if screen else {}),
        }
    }


def build_panchang_content(event, lang="en"):
    """
    The single place that turns the daily "panchang" AstroEvent into
    title/body/data -- used for both the Bell/push (get_user_notifications'
    PANCHANG section) and the Resource API (routes_event_resource.py), so
    the notification and the Summary screen it opens always say the same
    thing. Reuses card_service.build_good_morning_card() for the Abhijit
    Muhurta / Rahu Kaal text instead of recomputing it.
    """
    event_id = getattr(event, "id", None)
    event_date = getattr(event, "date", None)
    meta = getattr(event, "meta", None) or {}

    if not event_id:
        return None

    good_morning = build_good_morning_card(meta) or {}
    times = good_morning.get("meta", {})
    title, body = push_texts.panchang_text(
        (meta.get("tithi") or {}).get("name"), times.get("abhijit"), times.get("rahu_kaal"), lang,
    )

    data = {
        "type": "panchang",
        "event_id": str(event_id)
    }
    if event_date is not None:
        data["date"] = str(event_date)

    return {
        "title": title,
        "body": body,
        "data": data
    }


def build_personalization_context(events):
    """
    Run-level precompute for get_user_notifications(), built ONCE per
    scheduler run instead of once per user.

    get_users_for_transit(), get_users_for_dasha_change() and the Panchak
    "already running yesterday?" lookup each return the SAME result for
    every user in a run, yet were re-executed inside the per-user loop --
    N users x (transit events + 2 full scans + panchak lookups). This
    calls the exact same, unmodified selection functions once and keeps
    only plain values (user ids, strings, dates), never ORM instances:
    the scheduler commits per user, which expires instances, and touching
    an expired instance's attributes would re-query.

    Every part is independent and optional. A part that fails here is
    simply left out (transit: event id absent; dasha: None; panchak:
    event id absent), and get_user_notifications() then falls back to the
    original per-user call for that part -- identical to pre-precompute
    behavior, including its own error handling.
    """
    context = {
        "transit": {},        # event_id -> {user_id: [{"planet", "house"}, ...]}
        "dasha_pre": None,    # {user_id: [{"mahadasha", "antardasha", "start_date"}, ...]}
        "dasha_today": None,  # {user_id: [{"mahadasha", "antardasha"}, ...]}
        "new_month": {},      # {user_id: date} -- Inner Sky members, only on the morning of the 1st
        "panchak_running": {},  # panchak event_id -> bool (row exists for event.date - 1)
    }

    for event in events:
        event_type = getattr(event, "type", None)
        event_id = getattr(event, "id", None)

        if event_type != "transit" or not event_id:
            continue

        try:
            per_user = {}
            for u in get_users_for_transit(event):
                per_user.setdefault(u["user"].id, []).append(
                    {"planet": u["planet"], "house": u["house"]}
                )
            context["transit"][event_id] = per_user
        except Exception as e:
            print(f"❌ Transit precompute error for event {event_id}: {str(e)} (per-user fallback)")

    try:
        dasha_pre = {}
        for d in get_users_for_dasha_change(days_before=5):
            dasha_pre.setdefault(d["user"].id, []).append({
                "mahadasha": d["mahadasha"],
                "antardasha": d["antardasha"],
                "start_date": d["start_date"],
            })
        context["dasha_pre"] = dasha_pre
    except Exception as e:
        print(f"❌ Dasha T-5 precompute error: {str(e)} (per-user fallback)")

    try:
        dasha_today = {}
        for d in get_users_for_dasha_change():
            dasha_today.setdefault(d["user"].id, []).append({
                "mahadasha": d["mahadasha"],
                "antardasha": d["antardasha"],
            })
        context["dasha_today"] = dasha_today
    except Exception as e:
        print(f"❌ Dasha start precompute error: {str(e)} (per-user fallback)")

    today = datetime.now(IST).date()
    if today.day == 1 and os.getenv("NOTIFICATION_SLOT", "").strip().lower() == "morning":
        try:
            context["new_month"] = {profile_id: today for profile_id in member_profiles()}
        except Exception as e:
            print(f"❌ Inner Sky members error: {str(e)} (no month notice)")

    for event in events:
        try:
            event_type = getattr(event, "type", None)
            event_id = getattr(event, "id", None)
            event_date = getattr(event, "date", None)

            if event_type != "panchak" or not event_id or not event_date:
                continue

            prev_day = event_date - timedelta(days=1)
            context["panchak_running"][event_id] = AstroEvent.query.filter_by(
                type="panchak",
                date=prev_day
            ).first() is not None
        except Exception as e:
            print(f"❌ Panchak precompute error: {str(e)} (per-user fallback)")

    return context


def get_user_notifications(user, events, *, context=None):
    """
    Returns personalized notifications for a user. There is no generic
    "global" fallback section any more -- if nothing below has anything
    eligible to say, this simply returns an empty list (v1.1 freeze:
    the generic "Aaj ka Din Mahatvapurn Hai" fallback is removed and
    must never be sent).

    `context` (keyword-only, optional) is build_personalization_context()'s
    run-level precompute. Omitted/None -> every section runs its original
    per-user query, exactly as before. Selection, wording, identities and
    ordering are the same either way.
    """

    final_notifications = []
    seen = set()
    # Unset or unknown is English (AppUser.lang), never device guesswork.
    lang = push_texts.lang_of(user)

    # ---------------------------
    # 🔹 EVENT (VRAT / FESTIVAL) -- sole owner of AstroEvent notifications
    # ---------------------------
    # One AstroEvent produces exactly one notification. This is the only
    # section allowed to turn a vrat/festival AstroEvent into a
    # notification; its dedup identity (event_scheduler.py) is the
    # AstroEvent's own id, so there is exactly one code path and one key
    # per event -- never two. Content comes from build_event_content()
    # above, shared with the Step 5A topic broadcast.
    for event in events:
        event_id = getattr(event, "id", None)

        if event_id in seen:
            continue

        # 🔒 Selection layer: morning may only select TODAY's vrat/festival;
        # evening may only select a TOMORROW reminder for one. This is a
        # selection decision (should this AstroEvent become a notification
        # right now), not content -- build_event_content() stays a pure
        # AstroEvent -> title/body/payload function with no knowledge of
        # slot or runtime context.
        relative_day = get_relative_day(getattr(event, "date", None))
        slot = os.getenv("NOTIFICATION_SLOT", "").strip().lower()

        if slot == "morning" and relative_day != TODAY:
            continue
        if slot == "evening" and relative_day != TOMORROW:
            continue
        if slot not in ("morning", "evening"):
            continue

        content = build_event_content(event, lang)
        if not content:
            continue

        seen.add(event_id)
        final_notifications.append(content)

    # ---------------------------
    # 🔹 TRANSIT (N3 -- personalized, T-1)
    # ---------------------------
    # Product rule: exactly ONE notification per (user, transit), delivered
    # the day BEFORE the transit date -- not a same-day "already happened"
    # notice (the pre-N3 wording/timing this replaces). Mirrors the EVENT
    # section's own TOMORROW-reminder gating above (relative_day.py, never
    # hand-rolled): only the evening slot may select a transit AstroEvent
    # dated TOMORROW (relative to the actual moment this job runs, not
    # target_date) -- this is also what makes a late-running evening job
    # refuse to send once the transit day has actually begun (delayed-cron
    # safety), and what stops the morning slot from ever double-sending the
    # same transit later the same day.
    # transit_map: event_id -> THIS user's own [{"planet", "house"}, ...],
    # in get_users_for_transit()'s original order. From the run-level
    # context when present, else the original per-user call.
    transit_map = {}
    precomputed_transit = context["transit"] if context is not None else {}

    for event in events:
        event_type = getattr(event, "type", None)
        event_id = getattr(event, "id", None)

        if event_type != "transit" or not event_id:
            continue

        if event_id in precomputed_transit:
            transit_map[event_id] = precomputed_transit[event_id].get(user.id, [])
            continue

        try:
            transit_map[event_id] = [
                {"planet": u["planet"], "house": u["house"]}
                for u in get_users_for_transit(event)
                if u["user"].id == user.id
            ]
        except Exception as e:
            print(f"❌ Transit map error for event {event_id}: {str(e)}")
            continue

    transit_slot = os.getenv("NOTIFICATION_SLOT", "").strip().lower()

    for event in events:
        event_type = getattr(event, "type", None)
        event_id = getattr(event, "id", None)
        event_date = getattr(event, "date", None)

        if event_type != "transit" or not event_id:
            continue

        if transit_slot != "evening":
            continue
        if get_relative_day(event_date) != TOMORROW:
            continue

        for u in transit_map.get(event_id, []):
            try:
                event_id_str = f"transit_{event_id}_{u['planet']}_{u['house']}"

                if event_id_str in seen:
                    continue
                seen.add(event_id_str)

                content = build_transit_content(u["planet"], u["house"], lang)

                data = {
                    "type": "transit",
                    "event_id": str(event_id),
                    "planet": u["planet"],
                    "house": str(u["house"]),
                    "language": lang,
                }
                if event_date is not None:
                    data["transit_date"] = str(event_date)
                if content["url"]:
                    data["url"] = content["url"]

                final_notifications.append({
                    "title": content["title"],
                    "body": content["body"],
                    "data": data,
                })

            except Exception as e:
                print(f"❌ Transit user error: {str(e)}")
                continue

    # ---------------------------
    # 🔹 DASHA T-5 ALERT
    # ---------------------------
    if context is not None and context["dasha_pre"] is not None:
        t_minus_5_users = context["dasha_pre"].get(user.id, [])
    else:
        t_minus_5_users = [
            d for d in get_users_for_dasha_change(days_before=5)
            if d["user"].id == user.id
        ]

    # Once, in the morning: the send log is per slot, so without this both runs of the day would send it.
    if os.getenv("NOTIFICATION_SLOT", "").strip().lower() == "evening":
        t_minus_5_users = []

    for d in t_minus_5_users:
        event_id_str = f"dasha_pre_{user.id}_{d['mahadasha']}_{d['antardasha']}"

        if event_id_str in seen:
            continue
        seen.add(event_id_str)

        title, body = push_texts.dasha_soon_text(d["mahadasha"], d["antardasha"], d["start_date"], lang)
        final_notifications.append({
            "title": title,
            "body": body,
            "data": {
                "type": "dasha_pre",
                "screen": "dasha",
                "event_id": event_id_str,
                "mahadasha": d["mahadasha"],
                "antardasha": d["antardasha"],
                # N2.1 -- the authoritative UserDashaTimeline.start_date
                # this warning is about (services/personalization_engine.py
                # ::get_users_for_dasha_change(), unmodified query/selection
                # logic), so services/event_scheduler.py can derive this
                # notification's expires_at from the real transition date
                # instead of leaving it unexpired. Purely additive: event_id
                # (dedup identity), title, and body are all unchanged.
                "start_date": d["start_date"].isoformat(),
            }
        })

    # ---------------------------
    # 🔹 DASHA START (SAME DAY)
    # ---------------------------
    if context is not None and context["dasha_today"] is not None:
        dasha_users = context["dasha_today"].get(user.id, [])
    else:
        dasha_users = [
            d for d in get_users_for_dasha_change()
            if d["user"].id == user.id
        ]

    if os.getenv("NOTIFICATION_SLOT", "").strip().lower() == "evening":
        dasha_users = []

    for d in dasha_users:
        event_id_str = f"dasha_{user.id}_{d['mahadasha']}_{d['antardasha']}"

        if event_id_str in seen:
            continue
        seen.add(event_id_str)

        title, body = push_texts.dasha_started_text(d["mahadasha"], d["antardasha"], lang)
        final_notifications.append({
            "title": title,
            "body": body,
            "data": {
                "type": "dasha",
                "screen": "dasha",
                "event_id": event_id_str,
                "mahadasha": d["mahadasha"],
                "antardasha": d["antardasha"]
            }
        })

    # ---------------------------
    # 🔹 INNER SKY -- the members' new month, on the morning of the 1st
    # ---------------------------
    if context is not None and user.id in context["new_month"]:
        month = context["new_month"][user.id]
        title, body = push_texts.month_text(month, lang)
        final_notifications.append({
            "title": title,
            "body": body,
            "data": {
                "type": "inner_sky",
                "screen": "inner_sky",
                "event_id": f"{month:%Y_%m}",
            }
        })

    # ---------------------------
    # 🔹 PANCHAK
    # ---------------------------
    for event in events:
        try:
            event_type = getattr(event, "type", None)
            event_id = getattr(event, "id", None)
            event_date = getattr(event, "date", None)

            if event_type != "panchak" or not event_id or not event_date:
                continue

            # As for vrats: today's in the morning, tomorrow's in the evening.
            due = TOMORROW if os.getenv("NOTIFICATION_SLOT", "").strip().lower() == "evening" else TODAY
            if get_relative_day(event_date) != due:
                continue

            # 🔥 Only notify on the FIRST day of this Panchak window.
            # AstroEvent gets a fresh "panchak" row every day it stays active,
            # so a row dated "yesterday" means today is a continuation, not the start.
            if context is not None and event_id in context["panchak_running"]:
                already_running = context["panchak_running"][event_id]
            else:
                prev_day = event_date - timedelta(days=1)

                already_running = AstroEvent.query.filter_by(
                    type="panchak",
                    date=prev_day
                ).first()

            if already_running:
                continue

            event_id_str = f"panchak_{event_id}"

            if event_id_str in seen:
                continue
            seen.add(event_id_str)

            title, body = push_texts.panchak_text(get_relative_day(event_date), lang)
            final_notifications.append({
                "title": title,
                "body": body,
                "data": {
                    "type": "panchak",
                    "event_id": str(event_id)
                }
            })

        except Exception as e:
            print(f"❌ Panchak event error: {str(e)}")
            continue

    # ---------------------------
    # 🔹 PANCHANG (Today's Panchang -- one per day, not personalized)
    # ---------------------------
    # Content comes from build_panchang_content() above, shared with the
    # Resource API (routes_event_resource.py), so the notification and
    # the screen it opens can never disagree about what today's Panchang says.
    for event in events:
        try:
            event_type = getattr(event, "type", None)
            event_id = getattr(event, "id", None)

            if event_type != "panchang" or not event_id:
                continue

            # 🔒 Defensive validation: the scheduler intentionally hands
            # over both today's and tomorrow's AstroEvents (other sections
            # need the look-ahead for pre-event reminders). Panchang is a
            # same-day, morning-only notification, so this must not trust
            # that it was already filtered upstream -- it refuses on its
            # own even if tomorrow's Panchang (or an evening-slot run)
            # reaches this loop.
            if os.getenv("NOTIFICATION_SLOT", "").strip().lower() != "morning":
                continue

            if get_relative_day(getattr(event, "date", None)) != TODAY:
                continue

            event_id_str = f"panchang_{event_id}"

            if event_id_str in seen:
                continue

            content = build_panchang_content(event, lang)
            if not content:
                continue

            seen.add(event_id_str)
            final_notifications.append(content)

        except Exception as e:
            print(f"❌ Panchang notification error: {str(e)}")
            continue

    # 🔥 RETURN AT END ONLY
    return final_notifications