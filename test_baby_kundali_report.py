"""Rs499 Baby Janam Kundali report: evidence, prompt, narrative contract, PDF components,
order validation and a real PDF render (EN + HI). No database, no OpenAI.
Run: python -m pytest -q test_baby_kundali_report.py
"""
import os
import tempfile
import unittest
from datetime import date, timedelta
from types import SimpleNamespace

os.environ.setdefault("OPENAI_API_KEY", "sk-local-test-unused")

from modules.payments import baby_kundali_evidence as ev_mod  # noqa: E402
from modules.payments.baby_kundali_evidence import (  # noqa: E402
    GAND_MOOL, NAKSHATRAS, SYLLABLES, SYLLABLES_HI, BabyKundaliEvidenceError, birth_panchang,
    build_baby_kundali_evidence, chandra_house, nakshatra_index, sign_from_nakshatra_pada, tara_bal,
)
from modules.payments.baby_kundali_narrative import (  # noqa: E402
    SECTIONS, build_baby_kundali_prompt, pdf_components, validate_narrative,
)
from modules.payments.report_structured_output import ReportMetadataError  # noqa: E402
from modules.payments.order_service import OrderValidationError, validate_report_order_fields  # noqa: E402

LUCKNOW = (26.8467, 80.9462)
TODAY = date(2026, 12, 9)


def real_kundali(dob="2026-11-20", tob="10:30"):
    from full_kundali_api import calculate_full_kundali
    return calculate_full_kundali("Baby", dob, tob, *LUCKNOW, language="en")


def fake_narrative(lang, words_per_section=200):
    word = "शिशु" if lang == "hi" else "baby"
    return "\n\n".join(f"## {i}. {h}\n\n" + " ".join([word] * words_per_section)
                       for i, h in enumerate(SECTIONS[lang], 1))


class TablesTest(unittest.TestCase):
    def test_tables(self):
        self.assertEqual(len(NAKSHATRAS), 27)
        self.assertEqual(len(SYLLABLES), 27)
        self.assertEqual(sum(len(x) for x in SYLLABLES_HI), 108)
        self.assertEqual(SYLLABLES_HI[3][0], "ओ")          # Rohini pada 1
        self.assertEqual(SYLLABLES[0][3], "La")            # Ashwini pada 4
        self.assertEqual(GAND_MOOL, {"Ashwini", "Ashlesha", "Magha", "Jyeshtha", "Mula", "Revati"})
        self.assertEqual(nakshatra_index("Dhanishtha"), 22)
        self.assertEqual(nakshatra_index("Dhanishta"), 22)
        with self.assertRaises(BabyKundaliEvidenceError):
            nakshatra_index("Nope")

    def test_tara_chandra(self):
        self.assertEqual(tara_bal(0, 0), 1)
        self.assertEqual(tara_bal(0, 1), 2)
        self.assertEqual(tara_bal(26, 0), 2)
        self.assertEqual(tara_bal(0, 9), 1)
        self.assertEqual(chandra_house(11, 0), 2)
        self.assertEqual(sign_from_nakshatra_pada(0, 1), 0)     # Ashwini 1 -> Aries
        self.assertEqual(sign_from_nakshatra_pada(2, 2), 1)     # Krittika 2 -> Taurus
        self.assertEqual(sign_from_nakshatra_pada(26, 4), 11)   # Revati 4 -> Pisces

    def test_birth_panchang(self):
        p = birth_panchang(0.0, 130.0, "2026-11-20")          # 130 deg elongation -> tithi 11
        self.assertEqual(p["tithi_number"], 11)
        self.assertEqual(p["paksha"], "Shukla")
        self.assertEqual(p["weekday"], "Friday")


class EvidenceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.k = real_kundali()
        cls.ev = build_baby_kundali_evidence(cls.k, "2026-11-20", *LUCKNOW, today=TODAY)

    def test_moon_and_naamakshar_match_kundali(self):
        moon = next(p for p in self.k["Planets"] if p["name"] == "Moon")
        self.assertEqual(self.ev["moon"]["nakshatra"], moon["nakshatra"])
        self.assertEqual(self.ev["moon"]["pada"], moon["pada"])
        n = nakshatra_index(moon["nakshatra"])
        self.assertEqual(self.ev["naamakshar"]["hi"], SYLLABLES_HI[n][moon["pada"] - 1])

    def test_dasha_covers_20_years(self):
        d = self.ev["dasha"]
        self.assertEqual(d[0]["start"], "2026-11-20")
        self.assertTrue(d[-1]["end"].startswith("2046-11"))
        periods = [a for x in d for a in x["periods"]]
        self.assertGreaterEqual(len(periods), 3)
        for a, b in zip(periods, periods[1:]):
            self.assertEqual(a["end"], b["start"])

    def test_sanskar_dates_in_window_and_future(self):
        birth = date(2026, 11, 20)
        for s in self.ev["sanskar"]:
            for d in s["dates"]:
                dd = date.fromisoformat(d["date"])
                self.assertGreater(dd, TODAY)
                self.assertGreaterEqual(dd, date.fromisoformat(s["window"][0]))
                self.assertLessEqual(dd, date.fromisoformat(s["window"][1]))
                self.assertNotIn(d["tara"], ev_mod.TARA_BAD)
                self.assertNotIn(d["chandra"], ev_mod.CHANDRA_BAD)
        naam = next(s for s in self.ev["sanskar"] if s["key"] == "naamkaran")
        self.assertEqual(naam["status"], "dates")
        self.assertLessEqual(date.fromisoformat(naam["dates"][-1]["date"]), birth + timedelta(days=45))

    def test_old_child_naamkaran_window_past(self):
        k = real_kundali("2025-06-01", "06:00")
        ev = build_baby_kundali_evidence(k, "2025-06-01", *LUCKNOW, today=TODAY)
        self.assertEqual(next(s for s in ev["sanskar"] if s["key"] == "naamkaran")["status"], "past")

    def test_age_limits(self):
        with self.assertRaises(BabyKundaliEvidenceError):
            build_baby_kundali_evidence(self.k, "2026-11-20", *LUCKNOW, today=date(2026, 11, 1))
        with self.assertRaises(BabyKundaliEvidenceError):
            build_baby_kundali_evidence(self.k, "2026-11-20", *LUCKNOW, today=date(2032, 1, 1))

    def test_gand_mool_shanti_date(self):
        # Fake chart with the Moon in Mula; fake Panchang returns Mula only on day 27.
        k = dict(self.k)
        k["Planets"] = [dict(p) for p in self.k["Planets"]]
        for p in k["Planets"]:
            if p["name"] == "Moon":
                p.update(nakshatra="Mula", pada=2, sign="Sagittarius")
        birth = date(2026, 11, 20)

        def fake_panchang(d, lat, lon, lang):
            name = "Mula" if d == birth + timedelta(days=27) else "Rohini"
            return {"date": d.isoformat(), "weekday": "Monday", "nakshatra": {"name": name, "pada": 1},
                    "tithi": {"name": "Dvitiya", "number": 2}, "yoga": {"name": "Siddhi"}, "karan": {"name": "Bava"}}
        ev = build_baby_kundali_evidence(k, "2026-11-20", *LUCKNOW, today=TODAY, panchang_fn=fake_panchang)
        self.assertTrue(ev["gand_mool"]["present"])
        self.assertEqual(ev["gand_mool"]["shanti_date"], (birth + timedelta(days=27)).isoformat())
        self.assertEqual(ev["naamakshar"]["hi"], "यो")

    def test_prompt_has_facts_and_headings(self):
        for lang in ("en", "hi"):
            prompt = build_baby_kundali_prompt(self.ev, lang)
            for i, h in enumerate(SECTIONS[lang], 1):
                self.assertIn(f"## {i}. {h}", prompt)
            self.assertIn(self.ev["moon"]["nakshatra"], prompt)
            self.assertIn(self.ev["sanskar"][0]["dates"][0]["date"], prompt)
            self.assertIn("No gemstones", prompt)

    def test_pdf_components(self):
        for lang in ("en", "hi"):
            c = pdf_components(self.ev, lang)
            self.assertEqual(len(c["result_cards"]), 4)
            self.assertEqual(len(c["tables"]), 3)
            self.assertEqual([n["heading"] for n in c["notices"]][0], "Gand Mool" if lang == "en" else "गंड मूल")
            if lang == "hi":
                text = str(c)
                self.assertNotIn("Friday", text)
                self.assertNotIn("Ekadashi", text)


class NarrativeContractTest(unittest.TestCase):
    def test_valid(self):
        for lang in ("en", "hi"):
            self.assertTrue(validate_narrative("intro\n" + fake_narrative(lang), lang).startswith("## 1."))

    def test_rejects(self):
        with self.assertRaises(ReportMetadataError):
            validate_narrative(fake_narrative("en").replace("## 5.", "## X."), "en")
        with self.assertRaises(ReportMetadataError):
            validate_narrative(fake_narrative("en", 50), "en")
        for bad in ("We guarantee success.", "Wear a ruby gemstone.", "risk of death", "अल्पायु योग"):
            with self.assertRaises(ReportMetadataError):
                validate_narrative(fake_narrative("en") + " " + bad, "en")


class OrderValidationTest(unittest.TestCase):
    product = SimpleNamespace(generator="standard_v1", report_slug="baby_janam_kundali_report")
    base = {"name": "Aarav", "email": "a@example.com", "phone": "9999999999", "tob": "10:30",
            "pob": "Lucknow", "latitude": 26.8467, "longitude": 80.9462}

    def test_ok(self):
        validate_report_order_fields(self.product, dict(self.base, dob=(date.today() - timedelta(days=30)).isoformat()))

    def test_rejects(self):
        for dob in ((date.today() + timedelta(days=2)).isoformat(), "2015-01-01"):
            with self.assertRaises(OrderValidationError):
                validate_report_order_fields(self.product, dict(self.base, dob=dob))
        with self.assertRaises(OrderValidationError):
            validate_report_order_fields(self.product, dict(self.base, dob=date.today().isoformat(), latitude=0, longitude=0))


class WiringTest(unittest.TestCase):
    def test_tasks_and_migration(self):
        src = open("tasks.py", encoding="utf-8").read()
        for needle in ("build_baby_kundali_evidence(", "generate_baby_kundali_narrative(",
                       "baby_kundali_pdf_components(baby_evidence", "baby_kundali_disclaimer(baby_language)"):
            self.assertIn(needle, src)
        mig = open("migrations/versions/b7d2e4f9c1a3_seed_baby_janam_kundali_report.py", encoding="utf-8").read()
        self.assertIn('"baby_janam_kundali_report", "Baby Janam Kundali Report", 499', mig)
        self.assertIn('down_revision = "a9c4e2f17b36"', mig)


class PdfRenderTest(unittest.TestCase):
    def test_render_en_hi(self):
        from pdf_generator_weasy import generate_pdf_report_weasy
        from kundali_chart_generator import generate_kundali_drawing
        from pypdf import PdfReader
        k = real_kundali()
        ev = build_baby_kundali_evidence(k, "2026-11-20", *LUCKNOW, today=TODAY)
        signs = ["Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo", "Libra", "Scorpio", "Sagittarius",
                 "Capricorn", "Aquarius", "Pisces"]
        with tempfile.TemporaryDirectory() as tmp:
            for lang in ("en", "hi"):
                out = os.path.join(tmp, f"baby_{lang}.pdf")
                generate_pdf_report_weasy(
                    output_path=out, user_info={"name": "Aarav", "dob": "2026-11-20", "tob": "10:30", "pob": "Lucknow"},
                    summary_blocks={}, gpt_response=fake_narrative(lang),
                    kundali_drawing=generate_kundali_drawing(planets=k["planets"], lagna_rashi=signs.index(k["lagna_sign"]) + 1),
                    used_placeholders=[], product="baby_janam_kundali_report", language=lang, **pdf_components(ev, lang))
                text = " ".join(p.extract_text() or "" for p in PdfReader(out).pages)
                self.assertGreaterEqual(len(PdfReader(out).pages), 4)
                self.assertIn(ev["sanskar"][0]["dates"][0]["date"][:4], text)


if __name__ == "__main__":
    unittest.main()


def test_sanskar_table_has_muhurat_app_and_consult_links():
    from modules.payments.baby_kundali_narrative import sanskar_cta
    for lang, site in (("en", "https://www.jyotishasha.com/panchang/muhurat"), ("hi", "https://www.jyotishasha.com/hi/panchang/muhurat")):
        cta = sanskar_cta(lang)
        urls = [l["url"] for line in cta["lines"] for l in line["links"]]
        assert site in urls
        assert any(u.startswith("https://play.google.com/store/apps/details?id=com.jyotishasha.app") for u in urls)
        assert any(u.startswith("https://wa.me/919118877495") for u in urls)
        assert "2100" in cta["lines"][1]["text"]
