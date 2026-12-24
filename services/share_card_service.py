"""Shareable daily image cards (rashifal per sign + today's panchang).

Rendered with Pillow. Devanagari needs complex text shaping (matras, conjuncts),
which Pillow does through libraqm; `Image.core` falls back to basic layout when
raqm is missing, so the layout engine is picked explicitly and checked at import
time (`RAQM_OK`) -- the route refuses to serve broken Hindi instead.

Pure functions: data in, JPEG bytes out. Caching lives in routes/share_cards.py.
Brand: ज्योतिष आशा / Jyotishasha only. Never a person's name on these cards.
"""

import io
import os
import re

from PIL import Image, ImageDraw, ImageFont, features

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
FONT_DIR = os.path.join(BASE_DIR, "fonts")
ZODIAC_DIR = os.path.join(BASE_DIR, "static", "share_cards", "zodiac")

W, H = 1080, 1350  # 4:5, full-width in WhatsApp chats and Instagram feed

RAQM_OK = features.check("raqm")
LAYOUT = ImageFont.Layout.RAQM if RAQM_OK else ImageFont.Layout.BASIC

# Same palette as the reels (video-toolkit/src/brand.ts) so every share looks like one brand.
NIGHT = (11, 10, 31)
INDIGO = (27, 20, 70)
VIOLET = (58, 42, 122)
SAFFRON = (255, 153, 51)
GOLD = (245, 196, 81)
CREAM = (255, 246, 229)
ROSE = (232, 84, 122)
GREEN = (110, 214, 150)
MUTED = (200, 190, 230)

SITE = "jyotishasha.com"

SIGN_HI = {
    "aries": "मेष", "taurus": "वृषभ", "gemini": "मिथुन", "cancer": "कर्क",
    "leo": "सिंह", "virgo": "कन्या", "libra": "तुला", "scorpio": "वृश्चिक",
    "sagittarius": "धनु", "capricorn": "मकर", "aquarius": "कुंभ", "pisces": "मीन",
}

_font_cache = {}


def _font(name, size):
    key = (name, size)
    if key not in _font_cache:
        _font_cache[key] = ImageFont.truetype(os.path.join(FONT_DIR, name), size, layout_engine=LAYOUT)
    return _font_cache[key]


def body(size):
    return _font("Mukta-500.ttf", size)


def bold(size):
    return _font("Mukta-800.ttf", size)


def brand(size):
    return _font("TiroDevanagariHindi-400.ttf", size)


# Emoji / pictographs (e.g. the "💡" in tips) have no glyph in our fonts and
# would render as boxes.
_EMOJI = re.compile(
    "[\U0001F000-\U0001FAFF☀-➿⬀-⯿️‍⃣]"
)


def clean(text):
    return re.sub(r"\s+", " ", _EMOJI.sub("", text or "")).strip()


def _background():
    img = Image.new("RGB", (W, H), NIGHT)
    d = ImageDraw.Draw(img)
    for y in range(H):
        t = y / H
        if t < 0.55:
            k = t / 0.55
            c = tuple(int(NIGHT[i] + (INDIGO[i] - NIGHT[i]) * k) for i in range(3))
        else:
            k = (t - 0.55) / 0.45
            c = tuple(int(INDIGO[i] + (VIOLET[i] - INDIGO[i]) * k) for i in range(3))
        d.line([(0, y), (W, y)], fill=c)
    # A fixed, deterministic star field (same every day, no randomness).
    for i in range(160):
        x = (i * 397) % W
        y = (i * 631) % H
        if 60 < x < W - 60 and 150 < y < H - 60:
            continue  # keep the reading area clean; stars only in the margins/header
        r = 1 + (i % 2)
        d.ellipse([x - r, y - r, x + r, y + r], fill=(190, 180, 230))
    # Gold frame
    d.rounded_rectangle([24, 24, W - 24, H - 24], radius=36, outline=GOLD, width=3)
    return img


def _overlay_box(img, box, radius=28, fill=(255, 255, 255, 22), outline=None):
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(layer).rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=2)
    img.paste(Image.alpha_composite(img.convert("RGBA"), layer).convert("RGB"))


def _wrap(draw, text, font, max_w):
    words = text.split(" ")
    lines, cur = [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if draw.textlength(trial, font=font) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def _fit_paragraph(draw, text, font, max_w, max_lines):
    """Wrap `text`; if it overflows, cut at the last full sentence that fits
    (। . ! ?) so the card never ends mid-thought. Falls back to an ellipsis."""
    lines = _wrap(draw, text, font, max_w)
    if len(lines) <= max_lines:
        return lines
    sentences = re.findall(r"[^।.!?]+[।.!?]?", text)
    kept = ""
    for s in sentences:
        trial = (kept + " " + s.strip()).strip()
        if len(_wrap(draw, trial, font, max_w)) <= max_lines:
            kept = trial
        else:
            break
    if kept:
        return _wrap(draw, kept, font, max_w)
    lines = lines[:max_lines]
    lines[-1] = lines[-1].rstrip(" ,") + "…"
    return lines


def _center(draw, y, text, font, fill):
    w = draw.textlength(text, font=font)
    draw.text(((W - w) / 2, y), text, font=font, fill=fill)


def _header(draw, date_line):
    draw.text((70, 62), "ज्योतिष आशा", font=brand(54), fill=GOLD)
    w = draw.textlength(date_line, font=body(32))
    draw.text((W - 70 - w, 78), date_line, font=body(32), fill=CREAM)
    draw.line([(70, 150), (W - 70, 150)], fill=(245, 196, 81), width=2)


def _footer(draw, img, hi, path):
    _overlay_box(img, (60, H - 190, W - 60, H - 60), radius=26, fill=(255, 153, 51, 40), outline=SAFFRON)
    draw = ImageDraw.Draw(img)
    line1 = ("पूरा पढ़ें: " if hi else "Read more: ") + SITE + path
    _center(draw, H - 175, line1, bold(36), GOLD)
    line2 = (
        "रोज़ पाने के लिए WhatsApp पर ज्योतिष आशा चैनल फॉलो करें"
        if hi else "Follow the Jyotishasha WhatsApp Channel for daily updates"
    )
    _center(draw, H - 120, line2, body(30), CREAM)
    return draw


def _jpeg(img):
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=88, optimize=True, progressive=True)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# Rashifal card
# ---------------------------------------------------------------------------

def render_rashifal_card(sign, lang, horoscope, weekday):
    """`horoscope` is the /api/daily-horoscope payload (build_daily_horoscope)."""
    hi = lang == "hi"
    img = _background()
    draw = ImageDraw.Draw(img)

    _header(draw, f"{horoscope.get('date', '')}, {weekday}")

    icon_path = os.path.join(ZODIAC_DIR, f"{sign}.png")
    if os.path.exists(icon_path):
        icon = Image.open(icon_path).convert("RGBA").resize((200, 200), Image.LANCZOS)
        img.paste(icon, ((W - 200) // 2, 175), icon)
        draw = ImageDraw.Draw(img)

    sign_name = SIGN_HI.get(sign, sign) if hi else sign.capitalize()
    title = f"{sign_name} राशिफल" if hi else f"{sign_name} Horoscope"
    _center(draw, 375, title, bold(84), GOLD)
    _center(draw, 485, "आज का दैनिक राशिफल" if hi else "Today's Daily Horoscope", body(36), MUTED)

    # Reading box
    box_top, box_bottom = 555, 1010
    _overlay_box(img, (60, box_top, W - 60, box_bottom))
    draw = ImageDraw.Draw(img)
    x, max_w = 100, W - 200
    y = box_top + 30

    intro = clean(horoscope.get("intro"))
    f_intro = bold(40)
    intro_lines = _fit_paragraph(draw, intro, f_intro, max_w, 3)
    for ln in intro_lines:
        draw.text((x, y), ln, font=f_intro, fill=CREAM)
        y += 56
    y += 14

    para = clean(horoscope.get("paragraph"))
    f_para = body(35)
    line_h = 52
    room = (box_bottom - 25 - y) // line_h
    for ln in _fit_paragraph(draw, para, f_para, max_w, max(room, 1)):
        draw.text((x, y), ln, font=f_para, fill=(235, 228, 250))
        y += line_h

    # Lucky colour / number pills
    y = 1035
    labels = (("शुभ रंग", "शुभ अंक") if hi else ("Lucky colour", "Lucky number"))
    items = [
        f"{labels[0]}: {clean(str(horoscope.get('lucky_color', '')))}",
        f"{labels[1]}: {clean(str(horoscope.get('lucky_number', '')))}",
    ]
    f_pill = bold(34)
    widths = [draw.textlength(t, font=f_pill) + 60 for t in items]
    gap = 30
    px = (W - sum(widths) - gap) / 2
    for t, w in zip(items, widths):
        _overlay_box(img, (px, y, px + w, y + 66), radius=33, fill=(245, 196, 81, 46), outline=GOLD)
        draw = ImageDraw.Draw(img)
        draw.text((px + 30, y + 8), t, font=f_pill, fill=GOLD)
        px += w + gap

    tip = clean(horoscope.get("tips"))
    if tip:
        tip_lines = _fit_paragraph(draw, tip, body(32), W - 160, 1)
        _center(draw, 1110, tip_lines[0], body(32), SAFFRON)

    _footer(draw, img, hi, f"{'/hi' if hi else ''}/daily-horoscope/{sign}")
    return _jpeg(img)


# ---------------------------------------------------------------------------
# Panchang card
# ---------------------------------------------------------------------------

def _hm(value):
    """'2026-12-09 06:21' -> '06:21' (keeps plain 'HH:MM' as is)."""
    value = str(value or "")
    return value.split(" ")[-1] if " " in value else value


def render_panchang_card(p, lang, date_label, city_label):
    """`p` is calculate_panchang(...) output for today."""
    hi = lang == "hi"
    img = _background()
    draw = ImageDraw.Draw(img)

    _header(draw, f"{date_label}, {p.get('weekday', '')}")

    _center(draw, 180, "आज का पंचांग" if hi else "Today's Panchang", bold(84), GOLD)
    sub = clean(p.get("month_name", ""))
    sub = (f"{sub} मास • " if hi else f"{sub} month • ") + (
        f"समय: {city_label}" if hi else f"Timings: {city_label}"
    )
    _center(draw, 290, sub, body(34), MUTED)

    tithi = p.get("tithi") or {}
    nak = p.get("nakshatra") or {}
    tithi_val = clean(f"{tithi.get('paksha', '')} {tithi.get('name', '')}")
    if tithi.get("end_ist"):
        tithi_val += (f" ({_hm(tithi['end_ist'])} तक)" if hi else f" (till {_hm(tithi['end_ist'])})")
    nak_val = clean(nak.get("name", ""))
    if nak.get("pada"):
        nak_val += f" ({'पाद' if hi else 'Pada'} {nak['pada']})"

    rows = [
        ("तिथि" if hi else "Tithi", tithi_val, CREAM),
        ("नक्षत्र" if hi else "Nakshatra", nak_val, CREAM),
        ("योग" if hi else "Yoga", clean((p.get("yoga") or {}).get("name", "")), CREAM),
        ("करण" if hi else "Karana", clean((p.get("karan") or {}).get("name", "")), CREAM),
        ("सूर्योदय / सूर्यास्त" if hi else "Sunrise / Sunset", f"{p.get('sunrise', '')} / {p.get('sunset', '')}", CREAM),
    ]
    rk = p.get("rahu_kaal") or {}
    ab = p.get("abhijit_muhurta") or {}
    rows.append(("राहु काल" if hi else "Rahu Kaal", f"{rk.get('start', '')} – {rk.get('end', '')}", ROSE))
    if ab.get("start"):
        rows.append(("अभिजीत मुहूर्त" if hi else "Abhijit Muhurat", f"{ab['start']} – {ab['end']}", GREEN))

    top = 360
    row_h = 74
    _overlay_box(img, (60, top, W - 60, top + 30 + row_h * len(rows)))
    draw = ImageDraw.Draw(img)
    y = top + 22
    f_label, f_val = body(36), bold(38)
    for i, (label, val, color) in enumerate(rows):
        draw.text((100, y), label, font=f_label, fill=MUTED)
        vw = draw.textlength(val, font=f_val)
        if vw > 560:
            val = _fit_paragraph(draw, val, f_val, 560, 1)[0]
            vw = draw.textlength(val, font=f_val)
        draw.text((W - 100 - vw, y - 2), val, font=f_val, fill=color)
        if i < len(rows) - 1:
            draw.line([(100, y + row_h - 14), (W - 100, y + row_h - 14)], fill=(255, 255, 255, 40), width=1)
        y += row_h

    # Shubh chaughadiya of the day
    day = (p.get("chaughadiya") or {}).get("day") or []
    shubh = [c for c in day if c.get("nature_en") == "shubh"]
    y = top + 30 + row_h * len(rows) + 30
    if shubh:
        _center(draw, y, "दिन के शुभ चौघड़िया" if hi else "Auspicious Chaughadiya (day)", bold(36), GOLD)
        y += 60
        parts = [f"{clean(c.get('name') if hi else c.get('name_en'))} {c['start']}–{c['end']}" for c in shubh]
        for ln in _wrap(draw, "  •  ".join(parts), body(33), W - 160)[:2]:
            _center(draw, y, ln, body(33), CREAM)
            y += 48

    note = []
    if (p.get("panchak") or {}).get("active"):
        note.append("आज पंचक है" if hi else "Panchak today")
    if (p.get("bhadra") or {}).get("is_bhadra"):
        note.append("आज भद्रा है" if hi else "Bhadra today")
    if note and y < H - 260:
        _center(draw, y + 6, " • ".join(note), bold(32), ROSE)

    _footer(draw, img, hi, f"{'/hi' if hi else ''}/today-panchang")
    return _jpeg(img)
