"""Rs51 Personal Numerology Report (numerology_v1): numbers, prompt, order validation,
generation -> PDF (EN + HI) -> email, retry and fail-closed behaviour.

Uses the same local PostgreSQL as the R1-R6 regression scripts; OpenAI and SMTP are faked.
Run: python -m pytest -q test_numerology_report.py
"""
import os
import shutil
import sys
import tempfile
import unittest

LOCAL_DB_URL = "postgresql://jyotishasha_dev:dcaslQQbyPSBsvTg2UEa@localhost:5432/jyotishasha_local"
os.environ["DATABASE_URL"] = LOCAL_DB_URL
os.environ.setdefault("OPENAI_API_KEY", "sk-local-test-unused")
os.environ.setdefault("RAZORPAY_KEY_ID", "local-test-unused")
os.environ.setdefault("RAZORPAY_KEY_SECRET", "local-test-unused")

from app import app  # noqa: E402
from extensions import db  # noqa: E402
from models import Order  # noqa: E402
from pypdf import PdfReader  # noqa: E402
from unittest.mock import patch  # noqa: E402
from modules.payments.order_service import OrderService, OrderValidationError  # noqa: E402
from modules.payments.report_generation_dispatcher import KNOWN_GENERATORS  # noqa: E402
from modules.payments.report_product_registry import ReportProduct  # noqa: E402
from modules.numerology_report.numbers import calculate_numbers, full_profile, lo_shu, name_number, personal_months  # noqa: E402
from modules.numerology_report.prompt import build_prompt, section_headings  # noqa: E402
from modules.numerology_report import generator as gen  # noqa: E402

MARKER = "numerology-test-"


def narrative(language, year=2027, words_per_section=150, bad=False, focus="general"):
    filler = {"en": "You may notice this pattern in everyday work and family choices. ",
              "hi": "आप इस पैटर्न को रोज़ के काम और परिवार के फ़ैसलों में देख सकते हैं। "}[language]
    parts = []
    for i, h in enumerate(section_headings(language, year, focus), 1):
        parts.append(f"## {i}. {h}\n\n" + filler * (words_per_section // 12))
    text = "\n\n".join(parts)
    text += {"en": " March and October stand out.", "hi": " मार्च और अक्टूबर ख़ास रहेंगे।"}[language]
    return text + (" This is guaranteed." if bad else "")


class FakeExecutor:
    def __init__(self, outputs):
        self.outputs = list(outputs)
        self.prompts = []

    def run(self, prompt):
        self.prompts.append(prompt)
        return self.outputs.pop(0), {"model": "fake"}


def payload(**over):
    p = {"report_slug": "numerology_report", "name": "Asha Verma", "email": f"{MARKER}{os.getpid()}@example.com",
         "phone": "9999999999", "dob": "2000-02-22", "language": "en"}
    p.update(over)
    return p


class NumbersAndPrompt(unittest.TestCase):
    def test_numbers_match_website(self):
        self.assertEqual(calculate_numbers("2000-02-22"),
                         {"mulank": 4, "bhagyank": 8, "personal_year": 8, "target_year": 2027})
        self.assertEqual(calculate_numbers("1990-12-31")["mulank"], 4)
        self.assertEqual(calculate_numbers("2000-02-29")["mulank"], 2)
        self.assertEqual(calculate_numbers("1988-08-09")["bhagyank"], 7)  # 1+9+8+8+0+8+0+9=43 -> 7

    def test_lo_shu_name_and_months(self):
        g = lo_shu("2000-02-22", 4, 8)
        self.assertEqual(g["counts"][2], 4)
        self.assertEqual(g["repeated"], [2])
        self.assertIn(5, g["missing"])
        self.assertNotIn(8, g["missing"])
        self.assertNotIn(4, g["missing"])
        self.assertIsNone(name_number("आशा"))
        nn = name_number("Asha Verma")
        self.assertTrue(1 <= nn["number"] <= 9)
        pm = personal_months(8)
        self.assertEqual(len(pm), 12)
        self.assertEqual(pm[0], 9)  # 8 + 1 -> 9
        self.assertEqual(pm[1], 1)  # 8 + 2 = 10 -> 1
        prof = full_profile("Asha Verma", "2000-02-22")
        self.assertEqual((prof["mulank"], prof["bhagyank"], prof["personal_year"]), (4, 8, 8))
        self.assertIn("mulank_bhagyank_fit", prof)

    def test_prompt_carries_numbers_language_and_rules(self):
        n = full_profile("Asha Verma", "2000-02-22")
        n["dob"] = "2000-02-22"
        for lang in ("en", "hi"):
            prompt = build_prompt("Asha Verma", n, lang)
            self.assertIn("Mulank (from birth day): 4", prompt)
            self.assertIn("Personal Year 2027", prompt)
            for i, h in enumerate(section_headings(lang, 2027), 1):
                self.assertIn(f"## {i}. {h}", prompt)
            self.assertIn("Never promise or guarantee", prompt)
        self.assertIn("Devanagari", build_prompt("A", n, "hi"))
        love = build_prompt("Asha Verma", dict(n, focus="love_marriage"), "en")
        self.assertIn("Partner Mulank with your Mulank 4", love)
        self.assertIn("## 3. Partner Numbers That Match You", love)
        self.assertIn("TOPIC", love)
        self.assertNotIn("Partner Mulank", build_prompt("Asha Verma", dict(n, focus="career"), "en"))

    def test_validate_narrative(self):
        self.assertTrue(gen.validate_narrative("Intro\n" + narrative("en"), "en", 2027).startswith("## 1."))
        with self.assertRaises(gen.NumerologyReportError):
            gen.validate_narrative(narrative("en", bad=True), "en", 2027)
        with self.assertRaises(gen.NumerologyReportError):
            gen.validate_narrative(narrative("en").replace("## 4.", "4."), "en", 2027)
        # A repeated disclaimer (negated guarantee) is fine in both languages.
        gen.validate_narrative(narrative("en") + " Numerology does not guarantee any outcome.", "en", 2027)
        gen.validate_narrative(narrative("hi") + " यह किसी परिणाम की गारंटी नहीं देता।", "hi", 2027)
        gen.validate_narrative(narrative("hi") + " इसमें कोई गारंटी नहीं है।", "hi", 2027)
        with self.assertRaises(gen.NumerologyReportError):
            gen.validate_narrative(narrative("hi") + " सफलता की पूरी गारंटी है।", "hi", 2027)
        with self.assertRaises(gen.NumerologyReportError):
            gen.validate_narrative(narrative("en", words_per_section=30), "en", 2027)
        with self.assertRaises(gen.NumerologyReportError):
            gen.validate_narrative(narrative("en").replace("March", "x").replace("October", "y"), "en", 2027)

    def test_generator_is_known(self):
        self.assertIn("numerology_v1", KNOWN_GENERATORS)


class OrderAndGeneration(unittest.TestCase):
    def setUp(self):
        self.ctx = app.app_context()
        self.ctx.push()
        self.tmp = tempfile.mkdtemp()
        self.sent = []
        product = ReportProduct.query.get("numerology_report")
        self.assertIsNotNone(product, "run migration a9c4e2f17b36 first")
        self.assertEqual((product.price, product.generator, product.active), (51, "numerology_v1", True))

    def tearDown(self):
        Order.query.filter(Order.email.like(f"{MARKER}%")).delete(synchronize_session=False)
        db.session.commit()
        self.ctx.pop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _fake_send(self, to, subject, body, path, attachment_filename=None):
        copy = os.path.join(self.tmp, f"sent_{len(self.sent)}.pdf")
        shutil.copy(path, copy)
        self.sent.append({"to": to, "subject": subject, "body": body, "pdf": copy, "name": attachment_filename})

    def _paid_order(self, **over):
        order = OrderService().create_pending_order(payload(**over))
        order.payment_status = "PAID"
        order.status = "PAID"
        db.session.commit()
        return order

    def test_order_needs_only_dob_and_snapshots_price(self):
        order = OrderService().create_pending_order(payload())
        self.assertEqual(order.amount_paise, 5100)
        self.assertIsNone(order.tob)
        for bad in (payload(dob=""), payload(dob="2001-02-29"), payload(dob="2999-01-01"),
                    payload(language="fr"), {k: v for k, v in payload().items() if k != "phone"}):
            with self.assertRaises(OrderValidationError):
                OrderService().create_pending_order(bad)

    def _generate(self, language, outputs, **over):
        order = self._paid_order(language=language, **over)
        with patch.object(gen, "send_email", self._fake_send):
            gen.route_numerology_report_generation(order.id, executor=FakeExecutor(outputs), reports_dir=self.tmp)
        db.session.expire_all()
        return Order.query.get(order.id)

    def test_english_pdf_and_email(self):
        order = self._generate("en", [narrative("en")])
        self.assertEqual((order.report_stage, order.email_status), ("Ready", "SENT"))
        mail = self.sent[0]
        self.assertEqual(mail["subject"], "Your Personal Numerology Report")
        self.assertIn("Personal Numerology Report", mail["body"])
        reader = PdfReader(mail["pdf"])
        text = "\n".join(p.extract_text() for p in reader.pages)
        self.assertIn("Personal Numerology Report", text)
        self.assertIn("Mulank", text)
        self.assertIn("Personal Year 2027", text)
        self.assertIn("Lo Shu", text)
        self.assertIn("Repeated", text)
        self.assertIn("October", text)
        self.assertNotIn("TOB", text)
        self.assertNotIn("None", text)
        self.assertGreaterEqual(len(reader.pages), 3)

    def test_hindi_pdf(self):
        order = self._generate("hi", [narrative("hi")])
        self.assertEqual(order.report_stage, "Ready")
        text = "\n".join(p.extract_text() for p in PdfReader(self.sent[0]["pdf"]).pages)
        self.assertIn("मूलांक", text)
        self.assertNotIn("TOB", text)

    def test_focus_from_landing_page(self):
        order = OrderService().create_pending_order(payload(focus="job_change"))
        self.assertEqual(order.partner_payload, {"focus": "job_change"})
        self.assertEqual(OrderService().create_pending_order(payload()).partner_payload, {"focus": "general"})
        with self.assertRaises(OrderValidationError):
            OrderService().create_pending_order(payload(focus="lottery"))

    def test_wealth_report_has_own_title_headings_and_months(self):
        order = self._generate("en", [narrative("en", focus="wealth")], focus="wealth")
        self.assertEqual(order.report_stage, "Ready")
        mail = self.sent[0]
        self.assertEqual(mail["subject"], "Your Money & Wealth Numerology Report")
        text = "\n".join(p.extract_text() for p in PdfReader(mail["pdf"]).pages)
        self.assertIn("Money & Wealth Numerology Report", text)
        self.assertIn("Where Money Leaks", text)
        self.assertIn("Save; avoid lending", text)  # money month theme for Personal Month 2

    def test_hindi_love_report(self):
        order = self._generate("hi", [narrative("hi", focus="love_marriage")], focus="love_marriage")
        self.assertEqual(order.report_stage, "Ready")
        text = "\n".join(p.extract_text() for p in PdfReader(self.sent[0]["pdf"]).pages)
        self.assertIn("पार्टनर", text)

    def test_retry_once_on_invalid_output(self):
        order = self._generate("en", [narrative("en", bad=True), narrative("en")])
        self.assertEqual(order.report_stage, "Ready")

    def test_fails_closed_after_two_bad_outputs(self):
        order = self._paid_order()
        with self.assertRaises(gen.NumerologyReportError):
            gen.route_numerology_report_generation(
                order.id, executor=FakeExecutor([narrative("en", bad=True)] * 2), reports_dir=self.tmp)
        db.session.expire_all()
        self.assertEqual(Order.query.get(order.id).report_stage, "Failed")
        self.assertEqual(self.sent, [])

    # ---- Rs101 Couple Numerology Report ----
    def _couple(self, **over):
        return payload(report_slug="couple_numerology_report", partner={"name": "Ravi Verma", "dob": "1998-11-05"}, **over)

    def test_couple_order_needs_partner_and_costs_101(self):
        order = OrderService().create_pending_order(self._couple())
        self.assertEqual(order.amount_paise, 10100)
        self.assertEqual(order.partner_payload,
                         {"focus": "couple", "partner": {"name": "Ravi Verma", "dob": "1998-11-05"}})
        for bad in (payload(report_slug="couple_numerology_report"),
                    payload(report_slug="couple_numerology_report", partner={"name": "Ravi"}),
                    payload(report_slug="couple_numerology_report", partner={"name": "Ravi", "dob": "2999-01-01"})):
            with self.assertRaises(OrderValidationError):
                OrderService().create_pending_order(bad)
        with self.assertRaises(OrderValidationError):  # Rs51 product cannot be bought as a couple report
            OrderService().create_pending_order(payload(focus="couple"))

    def _generate_couple(self, language):
        order = OrderService().create_pending_order(self._couple(language=language))
        order.payment_status = order.status = "PAID"
        db.session.commit()
        fake = FakeExecutor([narrative(language, focus="couple")])
        with patch.object(gen, "send_email", self._fake_send):
            gen.route_numerology_report_generation(order.id, executor=fake, reports_dir=self.tmp)
        db.session.expire_all()
        return Order.query.get(order.id), fake

    def test_couple_english_pdf_prompt_and_email(self):
        order, fake = self._generate_couple("en")
        self.assertEqual((order.report_stage, order.email_status), ("Ready", "SENT"))
        prompt = fake.prompts[0]
        self.assertIn("Partner 1: Asha", prompt)
        self.assertIn("Partner 2: Ravi", prompt)
        self.assertIn("Mulank pair 4 + 5", prompt)
        mail = self.sent[0]
        self.assertEqual(mail["subject"], "Your Couple Numerology Report")
        self.assertIn("Ravi Verma", mail["body"])
        text = "\n".join(p.extract_text() for p in PdfReader(mail["pdf"]).pages)
        for needle in ("Couple Numerology Report", "Ravi Verma", "Lo Shu Grid: Asha", "Lo Shu Grid: Ravi",
                       "MULANK PAIR", "natural harmony", "Focus together", "5 November 1998"):
            self.assertIn(needle, text)
        self.assertNotIn("None", text)

    def test_couple_hindi_pdf(self):
        order, _ = self._generate_couple("hi")
        self.assertEqual(order.report_stage, "Ready")
        text = "\n".join(p.extract_text() for p in PdfReader(self.sent[0]["pdf"]).pages)
        # Devanagari text extraction is lossy in pypdf; check the language-neutral values instead.
        self.assertIn("4 · 5", text)
        self.assertIn("Asha · Ravi", text)
        self.assertIn("5 नवंबर 1998", text)

    def test_wrong_product_fails_closed(self):
        order = self._paid_order()
        order.product = "career_report"
        db.session.commit()
        with self.assertRaises(gen.NumerologyReportError):
            gen.route_numerology_report_generation(order.id, executor=FakeExecutor([]), reports_dir=self.tmp)


if __name__ == "__main__":
    unittest.main()
