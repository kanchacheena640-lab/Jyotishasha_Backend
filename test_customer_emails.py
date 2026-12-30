"""Customer emails: who gets the unpaid reminder / review request, once only.

Uses the local jyotishasha_local database only; email and Razorpay are mocked.
"""
import os
import unittest
from datetime import datetime, timedelta
from unittest import mock
from urllib.parse import urlparse

DB_URL = os.environ.get("DATABASE_URL", "")
if urlparse(DB_URL).hostname not in ("127.0.0.1", "localhost") or urlparse(DB_URL).path != "/jyotishasha_local":
    raise SystemExit("REFUSING TO RUN: test_customer_emails.py needs the local jyotishasha_local database.")
os.environ["ADMIN_BRIDGE_SECRET"] = "test-bridge-secret-123456789012345"
os.environ["REVIEW_LINK_SECRET"] = "test-review-secret-0123456789abcdef"

from flask import Flask

from extensions import db, jwt
import modules.models_user  # noqa: F401  (mapper needs AppUser)
from models import Order
from modules.customer_emails import content, service
from modules.customer_emails.models import CustomerEmail
from modules.payments.report_product_registry import ReportProduct
from modules.reviews.models import ReportReview
from routes.routes_customer_emails import routes_customer_emails

KEY = {"X-Admin-Bridge-Key": os.environ["ADMIN_BRIDGE_SECRET"]}
URL = "/admin/api/customer-emails"

app = Flask(__name__)
app.config.update(SQLALCHEMY_DATABASE_URI=DB_URL, JWT_SECRET_KEY="local-test-secret-key-0123456789abcdef")
db.init_app(app)
jwt.init_app(app)
app.register_blueprint(routes_customer_emails)

TABLES = [ReportProduct, Order, ReportReview, CustomerEmail]  # emptied before each test

PRODUCTS = [("marriage_report", "Marriage Report", 99, "standard_v1"), ("promotion_timing", "Promotion Report", 51, "focused_v1"),
            ("quick_call", "Call", 499, "consultation_v1")]


def order(email="a@example.com", hours=2.0, **over):
    row = dict(name="Asha", email=email, phone="1", product="marriage_report", dob="1990-01-01", tob="10:00", pob="Delhi",
               language="en", status="PENDING", payment_status="PAYMENT_PENDING", report_stage="Pending", amount_paise=9900,
               razorpay_order_id=f"rzp_{email}_{hours}", created_at=datetime.now() - timedelta(hours=hours))
    row.update(over)
    o = Order(**row)
    db.session.add(o)
    db.session.commit()
    return o


def bought(email="b@example.com", hours=500, **over):
    return order(email, hours, **{**dict(status="PAID", payment_status="PAID", report_stage="Ready", email_status="SENT"), **over})


class CustomerEmails(unittest.TestCase):
    def setUp(self):
        self.ctx = app.app_context()
        self.ctx.push()
        db.metadata.create_all(db.engine, tables=[m.__table__ for m in TABLES])
        for model in reversed(TABLES):
            model.query.delete()
        db.session.commit()
        for slug, name, price, gen in PRODUCTS:
            db.session.add(ReportProduct(report_slug=slug, name=name, price=price, generator=gen, prompt_template_id="x"))
        db.session.commit()
        self.mail = mock.patch("email_utils.send_text_email").start()
        self.rzp = mock.patch("config.razorpay_config.razorpay_client", new=mock.MagicMock()).start()
        self.rzp.order.fetch.return_value = {"status": "attempted", "amount_paid": 0}

    def tearDown(self):
        mock.patch.stopall()
        db.session.remove()
        self.ctx.pop()

    def to(self):
        return [c.args[0] for c in self.mail.call_args_list]

    # ---- reminder
    def test_only_one_to_24_hours(self):
        order("new@example.com", 0.5)
        order("ok@example.com", 1.2)
        order("old@example.com", 30)
        self.assertEqual(service.send_due_reminders(), 1)
        self.assertEqual(self.to(), ["ok@example.com"])

    def test_sent_once_only(self):
        order()
        service.send_due_reminders()
        self.assertEqual(service.send_due_reminders(), 0)
        self.assertEqual(self.mail.call_count, 1)

    def test_two_attempts_one_email_any_case(self):
        order("A@example.com", 3)
        order("a@example.com ", 2)
        service.send_due_reminders()
        service.send_due_reminders()
        self.assertEqual(self.mail.call_count, 1)

    def test_not_while_trying_again(self):
        order(hours=3)
        order(hours=0.2)
        self.assertEqual(service.send_due_reminders(), 0)

    def test_not_if_bought_meanwhile(self):
        order(hours=3)
        bought("A@example.com", 1)
        self.assertEqual(service.send_due_reminders(), 0)

    def test_old_purchase_does_not_block(self):
        order(hours=3)
        bought("a@example.com", 24 * 40)
        self.assertEqual(service.send_due_reminders(), 1)

    def test_not_if_razorpay_has_the_money_or_cannot_say(self):
        order()
        for reply in ({"status": "paid", "amount_paid": 9900}, {"status": "attempted", "amount_paid": 9900}):
            self.rzp.order.fetch.return_value = reply
            self.assertEqual(service.send_due_reminders(), 0)
        self.rzp.order.fetch.side_effect = RuntimeError
        self.assertEqual(service.send_due_reminders(), 0)
        self.assertEqual(CustomerEmail.query.count(), 0)

    def test_not_for_calls_nor_test_addresses(self):
        order("c@example.com", product="quick_call")
        order("owner@example.com")
        with mock.patch.dict(os.environ, {"INTERNAL_TEST_EMAILS": "Owner@example.com, x@y.zz"}):
            self.assertEqual(service.send_due_reminders(), 0)

    def test_failed_send_is_not_repeated(self):
        order()
        self.mail.side_effect = OSError("smtp down")
        self.assertEqual(service.send_due_reminders(), 0)
        self.mail.side_effect = None
        self.assertEqual(service.send_due_reminders(), 0)
        self.assertEqual(CustomerEmail.query.one().status, "failed")

    def test_second_worker_cannot_claim(self):
        o = order()
        self.assertIsNotNone(service._claim(o.id, "unpaid_1h"))
        self.assertIsNone(service._claim(o.id, "unpaid_1h"))

    def test_words_and_links(self):
        order("h@example.com", language="hi", product="promotion_timing")
        order("e@example.com")
        service.send_due_reminders()
        mails = {c.args[0]: c.args for c in self.mail.call_args_list}
        self.assertIn("प्रमोशन रिपोर्ट", mails["h@example.com"][2])
        self.assertIn("/hi/reports/focused/promotion-timing?utm_source=email&utm_medium=reminder&utm_campaign=unpaid_1h", mails["h@example.com"][2])
        self.assertIn("jyotishasha.com/reports/marriage_report?utm_source=email", mails["e@example.com"][2])
        self.assertIn("Marriage Report", mails["e@example.com"][2])

    def test_paths(self):
        p = content.report_page_path
        self.assertEqual(p("marriage_report", "standard_v1", True), "/reports/marriage_report")
        self.assertEqual(p("relationship_future_report", "love_premium_v1", True), "/hi/love/report/relationship_future_report")
        for slug, gen in (("dasha_phase_report", "standard_v1"), ("numerology_report", "numerology_v1"), ("quick_call", "consultation_v1")):
            self.assertIsNone(p(slug, gen, False))

    def test_off_by_default(self):
        with mock.patch.dict(os.environ, {"CHECKOUT_REMINDER_ENABLED": ""}), mock.patch("threading.Thread") as thread:
            service.start_reminder_loop(app)
            thread.assert_not_called()

    # ---- review request
    def test_review_candidates(self):
        first = bought(hours=900)
        last = bought("B@example.com", 100)
        bought("free@example.com", amount_paise=0)
        bought("late@example.com", email_status="FAILED")
        order("unpaid@example.com")
        done = bought("done@example.com")
        db.session.add(ReportReview(order_id=done.id, product=done.product, rating=5, body="x", display_name="D"))
        db.session.commit()
        self.assertEqual([o.id for o, _ in service.review_candidates()], [last.id])
        self.assertNotEqual(first.id, last.id)

    def test_review_send_once_with_link(self):
        o, other = bought(), bought("z@example.com")
        c = app.test_client()
        self.assertEqual(c.post(URL + "/reviews", json={"order_ids": [o.id]}, headers=KEY).get_json(), {"sent": 1, "failed": 0})
        self.assertEqual(c.post(URL + "/reviews", json={"order_ids": [o.id]}, headers=KEY).get_json(), {"sent": 0, "failed": 0})
        self.assertEqual(self.to(), ["b@example.com"])
        self.assertIn("/review#t=", self.mail.call_args.args[2])
        got = c.get(URL, headers=KEY).get_json()
        self.assertEqual([x["order_id"] for x in got["review_candidates"]], [other.id])
        self.assertEqual(len(got["log"]), 1)

    # ---- admin
    def test_admin_only(self):
        c = app.test_client()
        for call in (c.get(URL), c.post(URL + "/test", json={"to": "a@b.co"}), c.post(URL + "/reviews", json={"order_ids": [1]})):
            self.assertIn(call.status_code, (401, 403))
        self.mail.assert_not_called()

    def test_test_email(self):
        c = app.test_client()
        self.assertEqual(c.post(URL + "/test", json={"to": "me@example.com"}, headers=KEY).get_json(), {"sent": 4})
        self.assertEqual(set(self.to()), {"me@example.com"})
        self.assertTrue(all(x.args[1].startswith("[TEST]") for x in self.mail.call_args_list))
        self.assertEqual(c.post(URL + "/test", json={"to": "bad"}, headers=KEY).status_code, 400)
        self.assertEqual(c.post(URL + "/reviews", json={"order_ids": [True]}, headers=KEY).status_code, 400)


if __name__ == "__main__":
    unittest.main()
