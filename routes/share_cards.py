"""Shareable daily image cards for WhatsApp / social sharing.

GET /api/share-card/rashifal/<sign>.jpg?lang=hi|en
GET /api/share-card/panchang.jpg?lang=hi|en

Server load: each card is rendered at most once per IST day per worker
(12 signs x 2 languages + 2 panchang = 26 images, ~150-190 KB each) and kept in
memory; browsers/CDNs may cache it until IST midnight. Content comes from the
same sources as the pages: build_daily_horoscope() and calculate_panchang() for
Lucknow (the coordinates /today-panchang on the website uses).
"""

from datetime import datetime, timedelta

import pytz
from flask import Blueprint, Response, jsonify, request

from routes.daily_horoscope import MONTH_HI, ZODIACS, build_daily_horoscope
from services import share_card_service as cards

share_cards_bp = Blueprint("share_cards", __name__, url_prefix="/api/share-card")

IST = pytz.timezone("Asia/Kolkata")
PANCHANG_LAT, PANCHANG_LON = 26.8467, 80.9462  # Lucknow, same as website /today-panchang
CITY = {"hi": "लखनऊ", "en": "Lucknow"}
WEEKDAY_HI = ["सोमवार", "मंगलवार", "बुधवार", "गुरुवार", "शुक्रवार", "शनिवार", "रविवार"]

_cache = {}  # (kind, key, lang) -> (ist_date, bytes)


def _lang():
    lang = (request.args.get("lang") or "hi").lower()
    return lang if lang in ("hi", "en") else "hi"


def _date_label(now, lang):
    if lang == "hi":
        return f"{now.day} {MONTH_HI[now.month]} {now.year}"
    return now.strftime("%d %B %Y")


def _weekday(now, lang):
    return WEEKDAY_HI[now.weekday()] if lang == "hi" else now.strftime("%A")


def _jpeg_response(data, now):
    midnight = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    max_age = max(60, min(3600, int((midnight - now).total_seconds())))
    resp = Response(data, mimetype="image/jpeg")
    resp.headers["Cache-Control"] = f"public, max-age={max_age}"
    return resp


def _cached(key, today, render):
    hit = _cache.get(key)
    if hit and hit[0] == today:
        return hit[1]
    data = render()
    _cache[key] = (today, data)
    return data


@share_cards_bp.route("/rashifal/<sign>.jpg", methods=["GET"])
def rashifal_card(sign):
    if not cards.RAQM_OK:
        return jsonify({"error": "Card rendering unavailable"}), 503
    sign = sign.lower()
    if sign not in ZODIACS:
        return jsonify({"error": "Invalid zodiac sign"}), 400
    lang = _lang()
    now = datetime.now(IST)

    def render():
        horoscope = build_daily_horoscope(sign, lang)
        if horoscope is None:
            return None
        return cards.render_rashifal_card(sign, lang, horoscope, _weekday(now, lang))

    data = _cached(("rashifal", sign, lang), now.date(), render)
    if data is None:
        _cache.pop(("rashifal", sign, lang), None)
        return jsonify({"error": "Horoscope not found"}), 404
    return _jpeg_response(data, now)


@share_cards_bp.route("/panchang.jpg", methods=["GET"])
def panchang_card():
    if not cards.RAQM_OK:
        return jsonify({"error": "Card rendering unavailable"}), 503
    from services.panchang_engine import calculate_panchang  # heavy import, keep lazy

    lang = _lang()
    now = datetime.now(IST)

    def render():
        p = calculate_panchang(now.date(), PANCHANG_LAT, PANCHANG_LON, lang)
        return cards.render_panchang_card(p, lang, _date_label(now, lang), CITY[lang])

    data = _cached(("panchang", "", lang), now.date(), render)
    return _jpeg_response(data, now)
