"""Paid astrologer consultation booking (consultation_v1): order validation,
booking emails after payment, failure -> Failed, admin order details.

Uses the same local PostgreSQL as the other report-platform tests; SMTP is faked.
Run: python -m pytest -q test_consultation_booking.py
"""
import os
import unittest
from datetime import date, timedelta
from unittest.mock import patch

LOCAL_DB_URL = "postgresql://jyotishasha_dev:dcaslQQbyPSBsvTg2UEa@localhost:5432/jyotishasha_local"
os.environ["DATABASE_URL"] = LOCAL_DB_URL
os.environ.setdefault("OPENAI_API_KEY", "sk-local-test-unused")
os.environ.setdefault("RAZORPAY_KEY_ID", "local-test-unused")
os.environ.setdefault("RAZORPAY_KEY_SECRET", "local-test-unused")

from app import app  # noqa: E402
from extensions import db  # noqa: E402
from models import Order  # noqa: E402
from modules.consultation import booking  # noqa: E402
from modules.payments.order_service import OrderService, OrderValidationError  # noqa: E402
from modules.payments.report_generation_dispatcher import KNOWN_GENERATORS  # noqa: E402
from modules.payments.report_product_registry import ReportProduct  # noqa: E402

MARKER = "consult-test-"
PRICES = {"consultation_shiksha_sharma": 4999, "consultation_abhinav_dubey": 2100,
          "consultation_mohini_bhardwaj": 2100, "consultation_quick_call": 499, "consultation_birth_time": 3999}


def payload(**over):
    base = {
        "product": "consultation_abhinav_dubey", "name": "Ravi Kumar", "email": MARKER + "ravi@example.com",
        "phone": "9876543210", "dob": "1990-05-17", "tob": "08:30", "pob": "Lucknow", "language": "en",
        "preferred_date": (date.today() + timedelta(days=3)).isoformat(), "slot": "16-19",
        "question": "When will my job change happen?",
    }
    base.update(over)
    return base


class ConsultationBookingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ctx = app.app_context()
        cls.ctx.push()
        for slug, price in PRICES.items():
            if ReportProduct.query.get(slug) is None:
                db.session.add(ReportProduct(report_slug=slug, name=slug, price=price, currency="INR", active=True,
                                             generator="consultation_v1", prompt_template_id=slug,
                                             delivery_type="EMAIL_BOOKING"))
        db.session.commit()

    @classmethod
    def tearDownClass(cls):
        Order.query.filter(Order.email.like(MARKER + "%")).delete(synchronize_session=False)
        db.session.commit()
        cls.ctx.pop()

    def test_registry_prices_and_generator_known(self):
        self.assertIn("consultation_v1", KNOWN_GENERATORS)
        for slug, price in PRICES.items():
            self.assertEqual(ReportProduct.query.get(slug).price, price)
        self.assertEqual(set(PRICES), set(booking.ASTROLOGERS))

    def test_pending_order_snapshots_price_and_booking(self):
        order = OrderService().create_pending_order(payload(product="consultation_shiksha_sharma"))
        self.assertEqual(order.amount_paise, 4999 * 100)
        self.assertEqual(order.partner_payload["astrologer_name"], "Shiksha Sharma")
        self.assertEqual(order.partner_payload["slot"], "16-19")
        self.assertEqual(order.status, "PENDING")
        summary = booking.booking_summary(order)
        self.assertEqual(summary["slot"], "4 PM - 7 PM")
        self.assertRegex(summary["preferred_date"], r"^\d{2}-\d{2}-\d{4}$")

    def test_tob_pob_optional(self):
        order = OrderService().create_pending_order(payload(tob="", pob=""))
        self.assertEqual(order.amount_paise, 2100 * 100)

    def test_rejections(self):
        svc = OrderService()
        today = booking.now_ist().date()  # the code counts days in India
        bad = [
            payload(phone=""),
            payload(dob="17-05-1990"),
            payload(preferred_date=today.isoformat()),
            payload(preferred_date=(today + timedelta(days=61)).isoformat()),
            payload(preferred_date="2027-02-30"),
            payload(slot="9-10"),
            payload(question="   "),
            payload(question="x" * 1001),
            payload(tob="8.30"),
            payload(language="fr"),
        ]
        for p in bad:
            with self.subTest(p=p), self.assertRaises(OrderValidationError):
                svc.create_pending_order(p)

    def _paid(self, **over):
        order = OrderService().create_pending_order(payload(**over))
        order.status = order.payment_status = "PAID"
        db.session.commit()
        return order

    def test_paid_booking_sends_customer_and_admin_email(self):
        order = self._paid(language="hi", product="consultation_mohini_bhardwaj")
        sent = []
        with patch.dict(os.environ, {"CONSULTATION_ADMIN_EMAIL": "admin@example.com"}):
            booking.route_consultation_booking(order.id, send_fn=lambda to, s, b: sent.append((to, s, b)))
        db.session.refresh(order)
        self.assertEqual(order.report_stage, "Ready")
        self.assertEqual(order.email_status, "SENT")
        self.assertEqual([t for t, _, _ in sent], ["admin@example.com", order.email])
        admin_body, customer_body = sent[0][2], sent[1][2]
        self.assertIn("9876543210", admin_body)
        self.assertIn("When will my job change happen?", admin_body)
        self.assertIn("Mohini Bhardwaj", customer_body)
        self.assertIn("₹2100", customer_body)
        self.assertIn("wa.me/919118877495", customer_body)

    def test_birth_time_rectification_emails(self):
        for lang, words in (("hi", ("जन्म समय शुद्धि (3 सेशन)", "₹3999")), ("en", ("Birth Time Rectification (3 sessions)", "Rs 3999"))):
            order = self._paid(language=lang, product="consultation_birth_time", question="Married 12-02-2015")
            self.assertEqual(order.amount_paise, 399900)
            sent = []
            with patch.dict(os.environ, {"CONSULTATION_ADMIN_EMAIL": "admin@example.com"}):
                booking.route_consultation_booking(order.id, send_fn=lambda to, s, b: sent.append((to, s, b)))
            self.assertIn("BIRTH TIME RECTIFICATION", sent[0][2])
            self.assertIn("Life events:\nMarried 12-02-2015", sent[0][2])
            for word in (*words, "Married 12-02-2015"):
                self.assertIn(word, sent[1][2])
        with self.assertRaises(OrderValidationError):
            OrderService().create_pending_order(payload(product="consultation_birth_time", question=""))

    def test_customer_email_failure_marks_failed(self):
        order = self._paid()

        def send(to, subject, body):
            if to == order.email:
                raise OSError("smtp down")
        with patch.dict(os.environ, {"CONSULTATION_ADMIN_EMAIL": "admin@example.com"}):
            with self.assertRaises(OSError):
                booking.route_consultation_booking(order.id, send_fn=send)
        db.session.refresh(order)
        self.assertEqual(order.report_stage, "Failed")
        self.assertEqual(order.email_status, "FAILED")

    def test_admin_email_failure_does_not_block_customer(self):
        order = self._paid()
        sent = []

        def send(to, subject, body):
            if to == "admin@example.com":
                raise OSError("admin inbox down")
            sent.append(to)
        with patch.dict(os.environ, {"CONSULTATION_ADMIN_EMAIL": "admin@example.com"}):
            booking.route_consultation_booking(order.id, send_fn=send)
        db.session.refresh(order)
        self.assertEqual(sent, [order.email])
        self.assertEqual(order.report_stage, "Ready")

    def test_task_routes_consultation_without_report_generation(self):
        import tasks
        order = self._paid()
        with patch("email_utils.send_text_email") as fake:
            tasks._generate_and_send_report_core(order.id)
        db.session.refresh(order)
        self.assertEqual(order.report_stage, "Ready")
        self.assertGreaterEqual(fake.call_count, 1)

    def test_non_consultation_order_fails_closed(self):
        order = Order(name="X", email=MARKER + "x@example.com", product="consultation_abhinav_dubey",
                      status="PAID", payment_status="PAID", partner_payload=None)
        db.session.add(order)
        db.session.commit()
        with self.assertRaises(booking.ConsultationError):
            booking.route_consultation_booking(order.id, send_fn=lambda *a: None)

    def test_razorpay_order_route_rejects_bad_booking_before_razorpay(self):
        res = app.test_client().post("/api/razorpay-order", json=payload(slot="nope"))
        self.assertEqual(res.status_code, 400)




class QuickCallTest(unittest.TestCase):
    """Rs499 / $12 quick call: exact 20-min IST slots, prepaid, one booking per slot."""

    @classmethod
    def setUpClass(cls):
        cls.ctx = app.app_context()
        cls.ctx.push()
        if ReportProduct.query.get("consultation_quick_call") is None:
            db.session.add(ReportProduct(report_slug="consultation_quick_call", name="quick", price=499, currency="INR",
                                         active=True, generator="consultation_v1",
                                         prompt_template_id="consultation_quick_call", delivery_type="EMAIL_BOOKING"))
            db.session.commit()

    @classmethod
    def tearDownClass(cls):
        Order.query.filter(Order.email.like(MARKER + "%")).delete(synchronize_session=False)
        db.session.commit()
        cls.ctx.pop()

    def setUp(self):
        Order.query.filter(Order.product == "consultation_quick_call").delete(synchronize_session=False)
        db.session.commit()
        self.day = (booking.now_ist().date() + timedelta(days=2)).isoformat()

    def quick(self, **over):
        base = dict(product="consultation_quick_call", preferred_date=self.day, slot="10:20", question="")
        base.update(over)
        return payload(**base)

    def test_slot_grid(self):
        keys = booking.quick_slot_keys()
        self.assertEqual(keys[0], "10:00")
        self.assertEqual(keys[-1], "19:40")
        self.assertEqual(len(keys), 30)
        self.assertEqual(booking.quick_slot_label("12:40"), "12:40 PM - 1:00 PM")

    def test_order_price_and_exact_slot(self):
        order = OrderService().create_pending_order(self.quick())
        self.assertEqual(order.amount_paise, 49900)
        self.assertTrue(order.partner_payload["exact_slot"])
        self.assertEqual(booking.booking_summary(order)["slot"], "10:20 AM - 10:40 AM")

    def test_paid_slot_cannot_be_booked_again_and_shows_unavailable(self):
        order = OrderService().create_pending_order(self.quick())
        order.status = order.payment_status = "PAID"
        db.session.commit()
        with self.assertRaises(OrderValidationError):
            OrderService().create_pending_order(self.quick())
        from datetime import date as d
        slots = {s["key"]: s["available"] for s in booking.quick_slots_for(d.fromisoformat(self.day))}
        self.assertFalse(slots["10:20"])
        self.assertTrue(slots["10:40"])

    def test_unpaid_checkout_holds_slot_briefly(self):
        order = OrderService().create_pending_order(self.quick())
        with self.assertRaises(OrderValidationError):
            OrderService().create_pending_order(self.quick())
        from datetime import datetime as dt
        order.created_at = dt.utcnow() - timedelta(minutes=booking.PENDING_HOLD_MINUTES + 1)
        db.session.commit()
        OrderService().create_pending_order(self.quick())  # hold expired -> bookable

    def test_rejects_past_lead_and_off_grid(self):
        from datetime import date as d, datetime as dt
        now = dt(2027, 1, 5, 12, 0)
        slots = {s["key"]: s["available"] for s in booking.quick_slots_for(d(2027, 1, 5), now)}
        self.assertFalse(slots["13:40"])   # < 2 hours notice
        self.assertTrue(slots["14:00"])
        for bad in (self.quick(slot="10:10"), self.quick(slot="20:00"),
                    self.quick(preferred_date=(booking.now_ist().date() - timedelta(days=1)).isoformat()),
                    self.quick(preferred_date=(booking.now_ist().date() + timedelta(days=31)).isoformat())):
            with self.subTest(p=bad), self.assertRaises(OrderValidationError):
                OrderService().create_pending_order(bad)

    def test_usd_price_is_12(self):
        from modules.payments.geo_pricing import resolve_charge
        product = ReportProduct.query.get("consultation_quick_call")
        with patch.dict(os.environ, {"USD_CHECKOUT_ENABLED": "true"}):
            self.assertEqual(resolve_charge(product, "USD"), ("USD", 1200))

    def test_emails_say_exact_time(self):
        order = OrderService().create_pending_order(self.quick(language="hi"))
        order.status = order.payment_status = "PAID"
        db.session.commit()
        sent = []
        with patch.dict(os.environ, {"CONSULTATION_ADMIN_EMAIL": "admin@example.com"}):
            booking.route_consultation_booking(order.id, send_fn=lambda to, s, b: sent.append((to, s, b)))
        self.assertIn("QUICK CALL", sent[0][2])
        self.assertIn("10:20 AM - 10:40 AM", sent[1][2])
        self.assertIn("15-20 मिनट", sent[1][2])
        self.assertNotIn("24 घंटे", sent[1][2])

    def test_slots_endpoint(self):
        res = app.test_client().get(f"/api/consultation/quick-slots?date={self.day}")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(len(res.get_json()["slots"]), 30)
        self.assertEqual(app.test_client().get("/api/consultation/quick-slots?date=x").status_code, 400)

if __name__ == "__main__":
    unittest.main()
