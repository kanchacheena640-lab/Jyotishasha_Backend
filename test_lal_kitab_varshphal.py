"""Rs99 Lal Kitab Varshphal 2027 report: table, evidence, prompt, contract, PDF parts, wiring and a real PDF.
Run: python -m pytest -q test_lal_kitab_varshphal.py
"""
import os
import tempfile
import unittest
from types import SimpleNamespace

os.environ.setdefault("OPENAI_API_KEY", "sk-local-test-unused")

from modules.payments import lal_kitab_varshphal as v  # noqa: E402
from modules.payments.report_structured_output import ReportMetadataError  # noqa: E402
from modules.payments.order_service import validate_report_order_fields  # noqa: E402
from config.pricing import PRODUCT_PRICES  # noqa: E402

SIGNS = ["Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo", "Libra", "Scorpio", "Sagittarius",
         "Capricorn", "Aquarius", "Pisces"]
NATAL = {"Sun": 1, "Moon": 4, "Mars": 3, "Mercury": 7, "Jupiter": 2, "Venus": 9, "Saturn": 8, "Rahu": 12, "Ketu": 6}


def chart(houses):
    return {"planets": [{"name": n, "sign": SIGNS[h - 1]} for n, h in houses.items()]}


def fake(lang, n=170):
    w = "वर्ष" if lang == "hi" else "year"
    return "\n\n".join(f"## {i}. {h}\n\n" + " ".join([w] * n) for i, h in enumerate(v.SECTIONS[lang], 1))


class TableTest(unittest.TestCase):
    def test_rows_are_permutations(self):
        self.assertEqual(len(v.VARSHPHAL_TABLE), 12)
        for row in v.VARSHPHAL_TABLE:
            self.assertEqual(sorted(row), list(range(1, 13)))

    def test_age_and_house(self):
        self.assertEqual(v.varshphal_age("1990-05-10"), 38)
        self.assertEqual(v.varshphal_house(1, 38), 4)
        self.assertEqual(v.varshphal_house(1, 13), 1)


class EvidenceTest(unittest.TestCase):
    def test_moves(self):
        ev = v.build_varshphal_evidence(chart(NATAL), "1990-05-10")
        sun = next(p for p in ev["annual"]["placements"] if p["planet"] == "Sun")
        self.assertEqual((sun["natal_house"], sun["house"]), (1, 4))
        for lang in ("en", "hi"):
            p = v.build_varshphal_prompt(ev, lang)
            self.assertIn("Sun moves from birth house 1 to house 4", p)
            self.assertNotIn("1952", p.replace("Do not mention any book edition.", ""))
            c = v.pdf_components(ev, lang)
            self.assertEqual(len(c["result_cards"]), 3)
            self.assertEqual(c["result_cards"][0]["value"], "38")

    def test_contract(self):
        for lang in ("en", "hi"):
            v.validate_narrative(fake(lang), lang)
            with self.assertRaises(ReportMetadataError):
                v.validate_narrative(fake(lang, 20), lang)
            with self.assertRaises(ReportMetadataError):
                v.validate_narrative(fake(lang) + " 1952", lang)


class WiringTest(unittest.TestCase):
    def test_price_order_tasks_migration(self):
        self.assertEqual(PRODUCT_PRICES["lal_kitab_varshphal_2027"], 199)  # Rs199 since migration b9e2f4a7c1d6
        product = SimpleNamespace(report_slug="lal_kitab_varshphal_2027", generator="standard_v1", active=True)
        validate_report_order_fields(product, {"name": "A", "email": "a@example.com", "phone": "9999999999",
                                               "dob": "1990-05-10", "tob": "10:30", "pob": "Delhi",
                                               "latitude": 28.6, "longitude": 77.2, "language": "hi"})
        src = open("tasks.py", encoding="utf-8").read()
        for needle in ("lk_varshphal.build_varshphal_evidence(kundali, order[\"dob\"])", "lk_varshphal.generate_varshphal_narrative(",
                       "lk_varshphal.pdf_components(lkv_evidence", "lk_varshphal.disclaimer(lkv_language)", "lk_varshphal.chart_planets(lkv_evidence)"):
            self.assertIn(needle, src)
        mig = open("migrations/versions/f6c9e2b4d8a1_seed_lal_kitab_varshphal_2027.py", encoding="utf-8").read()
        self.assertIn('("lal_kitab_varshphal_2027", "Lal Kitab Varshphal 2027", 99)', mig)

    def test_same_table_as_website(self):
        fe = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "jyotishasha-frontend", "lib", "lalKitab.ts")
        if not os.path.exists(fe):
            self.skipTest("sibling frontend checkout not present")
        src = open(fe, encoding="utf-8").read()
        for row in v.VARSHPHAL_TABLE:
            self.assertIn("[" + ", ".join(map(str, row)) + "]", src)


class PdfRenderTest(unittest.TestCase):
    def test_real_pdf(self):
        from full_kundali_api import calculate_full_kundali
        from pdf_generator_weasy import generate_pdf_report_weasy
        from kundali_chart_generator import generate_kundali_drawing
        from pypdf import PdfReader
        k = calculate_full_kundali("Asha", "1990-05-10", "10:30", 28.6139, 77.2090, language="en")
        ev = v.build_varshphal_evidence(k, "1990-05-10")
        with tempfile.TemporaryDirectory() as tmp:
            for lang in ("en", "hi"):
                out = os.path.join(tmp, f"lkv_{lang}.pdf")
                generate_pdf_report_weasy(
                    output_path=out, user_info={"name": "Asha", "dob": "1990-05-10", "tob": "10:30", "pob": "Delhi"},
                    summary_blocks={}, gpt_response=fake(lang),
                    kundali_drawing=generate_kundali_drawing(planets=v.chart_planets(ev), lagna_rashi=1),
                    used_placeholders=[], product="lal_kitab_varshphal_2027", language=lang, **v.pdf_components(ev, lang))
                self.assertGreaterEqual(len(PdfReader(out).pages), 3)


if __name__ == "__main__":
    unittest.main()
