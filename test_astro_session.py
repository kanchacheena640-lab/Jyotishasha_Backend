"""Call-session payments from Ravi Om Joshi's site: fees, webhook hand-over (no network, no DB)."""
import os
import unittest
from unittest import mock

os.environ.setdefault("RAZORPAY_KEY_ID", "rzp_test_x")

from flask import Flask

from routes import routes_astro_session as mod

BOOKING = {"name": "Asha", "topic": "Kundali Milan", "date": "02-01-2027", "time": "11:00 AM"}


class AstroSessionTest(unittest.TestCase):
    def setUp(self):
        app = Flask(__name__)
        app.register_blueprint(mod.routes_astro_session)
        self.http = app.test_client()
        self.rzp = mock.MagicMock()
        self.rzp.order.create.return_value = {"id": "order_1"}
        self.mail = mock.MagicMock()
        for name, value in (("razorpay_client", self.rzp), ("send_text_email", self.mail)):
            patch = mock.patch.object(mod, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def order(self, **body):
        return self.http.post("/api/astro-session/order", json={**BOOKING, **body})

    def test_fee_comes_from_the_server(self):
        for plan, region, amount, currency in (("call45", "in", 99900, "INR"), ("call60", "in", 139900, "INR"),
                                               ("call45", "out", 5900, "USD"), ("call60", "out", 7900, "USD")):
            res = self.order(plan=plan, region=region, amount=1)
            self.assertEqual((res.status_code, res.json["amount"], res.json["currency"]), (200, amount, currency))
            sent = self.rzp.order.create.call_args[0][0]
            self.assertEqual((sent["amount"], sent["currency"], sent["notes"]["site"]), (amount, currency, "raviomjoshi"))

    def test_bad_booking_makes_no_order(self):
        for body in ({"plan": "x", "region": "in"}, {"plan": "call45", "region": "in", "name": " "}, {"plan": ["call45"]}):
            self.assertEqual(self.order(**body).status_code, 400)
        self.assertEqual(self.http.post("/api/astro-session/order", json=[1]).status_code, 400)
        self.rzp.order.create.assert_not_called()

    def test_razorpay_failure(self):
        self.rzp.order.create.side_effect = RuntimeError
        self.assertEqual(self.order(plan="call45", region="in").status_code, 502)

    def test_captured_payment(self):
        pay = {"id": "pay_1", "order_id": "order_1", "amount": 5900, "currency": "USD", "contact": "+1555",
               "notes": {"site": "raviomjoshi", **BOOKING, "name": "Asha\nBcc: x@y.z"}}
        self.assertTrue(mod.handle_captured(pay))
        to, subject, body = self.mail.call_args[0]
        self.assertEqual(to, "jraviom@gmail.com")
        self.assertNotIn("\n", subject)
        self.assertIn("USD 59.00", body)
        self.mail.side_effect = RuntimeError
        self.assertTrue(mod.handle_captured(pay))

    def test_notes_only_on_the_order(self):
        self.rzp.order.fetch.return_value = {"notes": {"site": "raviomjoshi", **BOOKING}}
        self.assertTrue(mod.handle_captured({"id": "p", "order_id": "o", "notes": []}))

    def test_other_payments_are_left_alone(self):
        self.rzp.order.fetch.return_value = {"notes": []}
        self.assertFalse(mod.handle_captured({"id": "p", "order_id": "o", "notes": {"report_slug": "x"}}))
        self.rzp.order.fetch.side_effect = RuntimeError
        self.assertFalse(mod.handle_captured({"id": "p", "order_id": "o", "notes": None}))
        self.mail.assert_not_called()


if __name__ == "__main__":
    unittest.main()
