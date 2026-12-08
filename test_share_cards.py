"""Share-card images (routes/share_cards.py, services/share_card_service.py).

Standalone: mounts only the share-card blueprint on a bare Flask app, stubs the
horoscope rotation (no database) and renders real JPEGs. Checks Devanagari
shaping is available (raqm), valid images come back, unknown signs are 400 and
each card is rendered once per IST day (cache).

Run: python test_share_cards.py
"""
import io
import unittest
from unittest import mock

from flask import Flask
from PIL import Image

import routes.share_cards as sc
from services import share_card_service as cards

ITEM = {"intro": "प्रिय मेष, आज का दिन शुभ है।", "paragraph": "काम में प्रगति होगी। " * 30,
        "tips": "💡 धैर्य रखें।", "lucky_color": "लाल", "lucky_number": "9",
        "date": "8 दिसंबर 2026", "sign": "aries", "lang": "hi"}


class ShareCardTests(unittest.TestCase):
    def setUp(self):
        sc._cache.clear()
        app = Flask(__name__)
        app.register_blueprint(sc.share_cards_bp)
        self.client = app.test_client()

    def test_raqm_available(self):
        self.assertTrue(cards.RAQM_OK, "libraqm missing: Hindi text would render broken")

    def test_rashifal_card_is_cached_jpeg(self):
        with mock.patch.object(sc, "build_daily_horoscope", return_value=dict(ITEM)) as b:
            r1 = self.client.get("/api/share-card/rashifal/aries.jpg?lang=hi")
            r2 = self.client.get("/api/share-card/rashifal/aries.jpg?lang=hi")
        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r1.mimetype, "image/jpeg")
        self.assertIn("max-age", r1.headers["Cache-Control"])
        img = Image.open(io.BytesIO(r1.data))
        self.assertEqual(img.size, (cards.W, cards.H))
        self.assertEqual(r1.data, r2.data)
        self.assertEqual(b.call_count, 1)  # rendered once, then served from cache

    def test_invalid_sign(self):
        self.assertEqual(self.client.get("/api/share-card/rashifal/pluto.jpg").status_code, 400)

    def test_missing_horoscope_is_404_and_not_cached(self):
        with mock.patch.object(sc, "build_daily_horoscope", return_value=None):
            self.assertEqual(self.client.get("/api/share-card/rashifal/leo.jpg").status_code, 404)
        self.assertNotIn(("rashifal", "leo", "hi"), sc._cache)

    def test_panchang_card(self):
        r = self.client.get("/api/share-card/panchang.jpg?lang=en")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Image.open(io.BytesIO(r.data)).size, (cards.W, cards.H))

    def test_emoji_stripped(self):
        self.assertEqual(cards.clean("💡 धैर्य  रखें।"), "धैर्य रखें।")


if __name__ == "__main__":
    unittest.main()
