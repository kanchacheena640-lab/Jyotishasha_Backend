"""Rs199 Lal Kitab Kundli report: evidence, prompt, narrative contract, PDF components,
order validation, wiring and a real PDF render (EN + HI). No database, no OpenAI.
Run: python -m pytest -q test_lal_kitab_report.py
"""
import os
import tempfile
import unittest
from types import SimpleNamespace

os.environ.setdefault("OPENAI_API_KEY", "sk-local-test-unused")

from modules.payments.lal_kitab_evidence import (  # noqa: E402
    RIN_RULES, LalKitabEvidenceError, build_lal_kitab_evidence, lk_house,
)
from modules.payments.lal_kitab_narrative import (  # noqa: E402
    SECTIONS, build_lal_kitab_prompt, pdf_components, validate_narrative,
)
from modules.payments.report_structured_output import ReportMetadataError  # noqa: E402
from modules.payments.order_service import OrderValidationError, validate_report_order_fields  # noqa: E402
from config.pricing import PRODUCT_PRICES  # noqa: E402

SIGNS = ["Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo", "Libra", "Scorpio", "Sagittarius",
         "Capricorn", "Aquarius", "Pisces"]


def chart(houses):
    return {"planets": [{"name": "Ascendant (Lagna)", "sign": "Libra"}] +
            [{"name": n, "sign": SIGNS[h - 1]} for n, h in houses.items()]}


B = {"Sun": 7, "Moon": 3, "Mars": 4, "Mercury": 1, "Jupiter": 10, "Venus": 6, "Saturn": 1, "Rahu": 9, "Ketu": 3}


def fake_narrative(lang, words_per_section=170):
    word = "उपाय" if lang == "hi" else "upay"
    return "\n\n".join(f"## {i}. {h}\n\n" + " ".join([word] * words_per_section)
                       for i, h in enumerate(SECTIONS[lang], 1))


class EvidenceTest(unittest.TestCase):
    def test_house_is_sign_number(self):
        self.assertEqual(lk_house({"longitude": 215.0}), 8)
        self.assertEqual(lk_house({"sign": "Pisces"}), 12)
        self.assertEqual(len(RIN_RULES), 9)

    def test_rin_and_weak(self):
        ev = build_lal_kitab_evidence(chart(B))
        keys = {r["key"] for r in ev["rin"]}
        self.assertEqual(keys, {"pitru", "stri", "sambandhi", "behen"})
        self.assertEqual(set(ev["weak"]), {"Sun", "Mars", "Jupiter", "Venus", "Saturn", "Rahu"})
        sun = next(p for p in ev["placements"] if p["planet"] == "Sun")
        self.assertEqual(sun["house"], 7)  # Lagna Libra is ignored

    def test_missing_planet(self):
        with self.assertRaises(LalKitabEvidenceError):
            build_lal_kitab_evidence({"planets": [{"name": "Sun", "sign": "Aries"}]})


class NarrativeTest(unittest.TestCase):
    def test_prompt_has_facts_and_headings(self):
        ev = build_lal_kitab_evidence(chart(B))
        for lang in ("en", "hi"):
            p = build_lal_kitab_prompt(ev, lang)
            self.assertIn("Pitru Rin", p)
            self.assertIn("Sun in house 7", p)
            for h in SECTIONS[lang]:
                self.assertIn(h, p)

    def test_contract(self):
        for lang in ("en", "hi"):
            self.assertTrue(validate_narrative("intro\n" + fake_narrative(lang), lang).startswith("## 1."))
            with self.assertRaises(ReportMetadataError):
                validate_narrative(fake_narrative(lang, 20), lang)
            with self.assertRaises(ReportMetadataError):
                validate_narrative(fake_narrative(lang) + " guarantee", lang)

    def test_pdf_components(self):
        ev = build_lal_kitab_evidence(chart(B))
        for lang in ("en", "hi"):
            c = pdf_components(ev, lang)
            self.assertEqual(len(c["result_cards"]), 3)
            self.assertEqual(len(c["tables"]), 3)
            if lang == "hi":
                self.assertNotIn("Saturn", str(c["tables"]))


class OrderAndWiringTest(unittest.TestCase):
    def test_price_and_validation(self):
        self.assertEqual(PRODUCT_PRICES["lal_kitab_report"], 199)
        product = SimpleNamespace(report_slug="lal_kitab_report", generator="standard_v1", active=True)
        base = {"name": "A", "email": "a@example.com", "phone": "9999999999", "dob": "1990-05-10", "tob": "10:30", "pob": "Delhi",
                "latitude": 28.6, "longitude": 77.2, "language": "en"}
        validate_report_order_fields(product, dict(base))
        with self.assertRaises(OrderValidationError):
            validate_report_order_fields(product, dict(base, latitude=0, longitude=0))

    def test_tasks_and_migration(self):
        src = open("tasks.py", encoding="utf-8").read()
        for needle in ("build_lal_kitab_evidence(kundali)", "generate_lal_kitab_narrative(",
                       "lal_kitab_pdf_components(lk_evidence", "lal_kitab_disclaimer(lk_language)", "lagna_rashi=1,"):
            self.assertIn(needle, src)
        mig = open("migrations/versions/e5b8d3a1c7f2_seed_lal_kitab_report.py", encoding="utf-8").read()
        self.assertIn('("lal_kitab_report", "Lal Kitab Kundli Report", 199)', mig)
        self.assertIn('down_revision = "d4a7c2e9f1b6"', mig)


class PdfRenderTest(unittest.TestCase):
    def test_real_pdf(self):
        from full_kundali_api import calculate_full_kundali
        from pdf_generator_weasy import generate_pdf_report_weasy
        from kundali_chart_generator import generate_kundali_drawing
        from pypdf import PdfReader
        k = calculate_full_kundali("Asha", "1990-05-10", "10:30", 28.6139, 77.2090, language="en")
        ev = build_lal_kitab_evidence(k)
        with tempfile.TemporaryDirectory() as tmp:
            for lang in ("en", "hi"):
                out = os.path.join(tmp, f"lk_{lang}.pdf")
                generate_pdf_report_weasy(
                    output_path=out, user_info={"name": "Asha", "dob": "1990-05-10", "tob": "10:30", "pob": "Delhi"},
                    summary_blocks={}, gpt_response=fake_narrative(lang),
                    kundali_drawing=generate_kundali_drawing(
                        planets=[{"name": p["planet"], "house": p["house"]} for p in ev["placements"]], lagna_rashi=1),
                    used_placeholders=[], product="lal_kitab_report", language=lang, **pdf_components(ev, lang))
                self.assertGreaterEqual(len(PdfReader(out).pages), 3)
                if lang == "en":
                    import shutil
                    shutil.copy(out, "/tmp/lk_sample_en.pdf")


class LockedRulesTest(unittest.TestCase):
    """Shiksha Sharma approved these on 13-12-2026. Change only with her sign-off."""

    def test_locked_rules(self):
        from modules.payments.lal_kitab_evidence import LK_DIGNITY, PAKKA_GHAR, PLANET_UPAY
        self.assertEqual(LK_DIGNITY["Rahu"], ([3, 6], [8, 9, 12]))
        self.assertEqual(LK_DIGNITY["Ketu"], ([9, 12], [6, 8]))
        self.assertEqual(PAKKA_GHAR, {"Sun": 1, "Moon": 4, "Mars": 3, "Mercury": 7, "Jupiter": 2, "Venus": 7,
                                      "Saturn": 8, "Rahu": 12, "Ketu": 6})
        text = " ".join(r[4][1] for r in RIN_RULES)
        self.assertNotIn("पीपल", text)
        self.assertNotIn("दवाइयां", text)
        for key, _, _, _, (en, hi) in RIN_RULES:
            if key != "ajanma":
                self.assertIn("equal", en, key)
                self.assertIn("बराबर", hi, key)
        self.assertIn("दूध से धोकर", PLANET_UPAY["Rahu"][1])
        self.assertIn("सफ़ेद गाय", PLANET_UPAY["Venus"][1])

    def test_same_as_website_copy(self):
        fe = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "jyotishasha-frontend", "lib", "lalKitab.ts")
        if not os.path.exists(fe):
            self.skipTest("sibling frontend checkout not present")
        src = open(fe, encoding="utf-8").read()
        from modules.payments.lal_kitab_evidence import PLANET_UPAY
        for _, _, _, _, (en, hi) in RIN_RULES:
            self.assertIn(en, src)
            self.assertIn(hi, src)
        for en, hi in PLANET_UPAY.values():
            self.assertIn(en, src)
            self.assertIn(hi, src)


class NoVedicSummaryCardTest(unittest.TestCase):
    """The Vedic Birth Chart Summary uses lagna houses, which contradict Lal Kitab houses."""

    def test_lal_kitab_branches_skip_birth_chart_summary(self):
        src = open(os.path.join(os.path.dirname(__file__), "tasks.py"), encoding="utf-8").read()
        for marker in ("prompt_final = build_lal_kitab_prompt(", "prompt_final = lk_varshphal.build_varshphal_prompt("):
            branch = src.split(marker, 1)[1].split("elif product_slug", 1)[0]
            self.assertIn("used_placeholders = []", branch)
            self.assertNotIn('"birth_chart_summary"', branch)


if __name__ == "__main__":
    unittest.main()
