from flask import Blueprint, request, jsonify
from datetime import datetime
import pytz
from scripts.daily_rotation_engine import run_daily_rotation_runtime

daily_bp = Blueprint("daily_bp", __name__)

ZODIACS = [
    "aries", "taurus", "gemini", "cancer", "leo", "virgo",
    "libra", "scorpio", "sagittarius", "capricorn", "aquarius", "pisces"
]

SIGN_HI = {
    "aries": "मेष", "taurus": "वृषभ", "gemini": "मिथुन", "cancer": "कर्क",
    "leo": "सिंह", "virgo": "कन्या", "libra": "तुला",
    "scorpio": "वृश्चिक", "sagittarius": "धनु",
    "capricorn": "मकर", "aquarius": "कुंभ", "pisces": "मीन"
}

MONTH_HI = {
    1: "जनवरी", 2: "फ़रवरी", 3: "मार्च", 4: "अप्रैल",
    5: "मई", 6: "जून", 7: "जुलाई", 8: "अगस्त",
    9: "सितंबर", 10: "अक्टूबर", 11: "नवंबर", 12: "दिसंबर"
}


# ---------------------------
# Daily Rotation Cache
# ---------------------------

ROTATION_CACHE = None
ROTATION_DATE = None


def get_cached_rotation():
    global ROTATION_CACHE, ROTATION_DATE

    ist = pytz.timezone("Asia/Kolkata")
    today = datetime.now(ist).date()

    if ROTATION_CACHE is None or ROTATION_DATE != today:
        ROTATION_CACHE = run_daily_rotation_runtime()
        ROTATION_DATE = today

    return ROTATION_CACHE


# ---------------------------
# Full Horoscope API
# ---------------------------

def build_daily_horoscope(sign, lang):
    """The /api/daily-horoscope payload for one sign, or None if missing.
    Shared with the share-card images (routes/share_cards.py) so a card always
    shows exactly what the page and the app show for the day."""
    data_en, data_hi = get_cached_rotation()
    data = data_hi if lang == "hi" else data_en

    result = data.get(sign)
    if not result:
        return None

    now = datetime.now(pytz.timezone("Asia/Kolkata"))  # IST, same as the rotation and summary

    if lang == "hi":
        today_date = f"{now.day} {MONTH_HI[now.month]} {now.year}"
        sign_name = SIGN_HI.get(sign, sign)
        heading = f"आज का राशिफल {sign_name} – {today_date}"
    else:
        today_date = now.strftime("%d %B %Y")
        sign_name = sign.capitalize()
        heading = f"Today's Daily Horoscope for {sign_name} – {today_date}"

    response = {
        **result,
        "heading": heading,
        "sign": sign,
        "date": today_date,
        "lang": lang
    }

    for k in ("intro", "paragraph", "tips"):
        if k in response and isinstance(response[k], str):
            response[k] = (
                response[k]
                .replace("{SIGN}", sign_name)
                .replace("{DATE}", today_date)
            )

    return response


@daily_bp.route("/api/daily-horoscope", methods=["GET"])
def get_daily_horoscope():
    sign = request.args.get("sign", "").lower()
    lang = request.args.get("lang", "en").lower()

    if sign not in ZODIACS:
        return jsonify({"error": "Invalid zodiac sign"}), 400

    response = build_daily_horoscope(sign, lang)
    if response is None:
        return jsonify({"error": "Horoscope not found"}), 404

    return jsonify(response), 200


# ---------------------------
# Horoscope Summary API (Home Page)
# ---------------------------

@daily_bp.route("/api/daily-horoscope-summary", methods=["GET"])
def get_daily_summary():
    lang = request.args.get("lang", "en").lower()

    # 🔁 Cached rotation
    data_en, data_hi = get_cached_rotation()
    data = data_hi if lang == "hi" else data_en

    ist = pytz.timezone("Asia/Kolkata")
    now = datetime.now(ist)
    today_date = now.strftime("%d %B %Y")

    summary = {}

    for sign in ZODIACS:
        item = data.get(sign)
        if not item:
            continue

        sign_name = SIGN_HI.get(sign, sign.capitalize()) if lang == "hi" else sign.capitalize()

        preview = item.get("intro", "")
        preview = preview.replace("{SIGN}", sign_name).replace("{DATE}", today_date)

        summary[sign] = {
            "preview": preview[:140],
            "lucky_color": item.get("lucky_color"),
            "lucky_number": item.get("lucky_number"),
        }

    response = jsonify({
        "date": today_date,
        "data": summary
    })

    # ⚡ 30 min cache
    response.headers["Cache-Control"] = "public, max-age=1800"

    return response, 200