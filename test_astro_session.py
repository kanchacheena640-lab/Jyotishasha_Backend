"""Call-session payments from Ravi Om Joshi's site: fees, webhook hand-over, emails (no network, no DB)."""
import os
import unittest
from unittest import mock

os.environ.setdefault("RAZORPAY_KEY_ID", "rzp_test_x")

from flask import Flask

from routes import routes_astro_session as mod

BOOKING = {"name": "Asha", "topic": "Kundali Milan", "date": "02-01-2027", "time": "11:00 AM",
           "whatsapp": "+1 555 0100", "email": "asha@example.com"}
NOTES = {"site": "raviomjoshi", "lang": "en", **BOOKING}
PAYMENT = {"id": "pay_1", "order_id": "order_1", "amount": 5900, "currency": "USD"}


class AstroSessionTest(unittest.TestCase):
    def setUp(self):
        app = Flask(__name__)
        app.register_blueprint(mod.routes_astro_session)
        self.http = app.test_client()
        self.rzp = mock.MagicMock()
        self.rzp.order.create.return_value = {"id": "order_1"}
        self.mail = mock.MagicMock()
        for name, value in (("razorpay_client", self.rzp), ("send_as_ravi", self.mail)):
            patch = mock.patch.object(mod, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def order(self, **body):
        return self.http.post("/api/astro-session/order", json={"plan": "call45", "region": "in", **BOOKING, **body})

    def notes(self):
        return self.rzp.order.create.call_args[0][0]["notes"]

    def test_fee_comes_from_the_server(self):
        for plan, region, amount, currency in (("call45", "in", 99900, "INR"), ("call60", "in", 139900, "INR"),
                                               ("call45", "out", 5900, "USD"), ("call60", "out", 7900, "USD")):
            res = self.order(plan=plan, region=region, amount=1)
            self.assertEqual((res.status_code, res.json["amount"], res.json["currency"]), (200, amount, currency))
            sent = self.rzp.order.create.call_args[0][0]
            self.assertEqual((sent["amount"], sent["currency"], sent["notes"]["site"]), (amount, currency, "raviomjoshi"))

    def test_notes_fit_razorpay(self):
        question = "प्रश्न " * 200
        self.order(question=question, dob="01-01-1990", tob="x" * 900, pob="y" * 900, name="z" * 900, extra="no")
        notes = self.notes()
        self.assertLessEqual(len(notes), 15)
        self.assertLessEqual(max(map(len, notes.values())), 256)
        self.assertEqual("".join(notes[f"question{i}"] for i in (1, 2, 3)), question.strip()[:750])
        self.assertNotIn("extra", notes)

    def test_bad_booking_makes_no_order(self):
        for body in ({"plan": "x"}, {"name": " "}, {"plan": ["call45"]}, {"email": "bad"}, {"whatsapp": ""}):
            self.assertEqual(self.order(**body).status_code, 400)
        self.assertEqual(self.http.post("/api/astro-session/order", json=[1]).status_code, 400)
        self.rzp.order.create.assert_not_called()

    def test_razorpay_failure(self):
        self.rzp.order.create.side_effect = RuntimeError
        self.assertEqual(self.order().status_code, 502)

    def test_both_emails(self):
        notes = {**NOTES, "name": "Asha\nBcc: x@y.z", "question1": "Will", "question2": " it work?"}
        mod.send_booking_emails(PAYMENT, notes)
        (to, subject, body), (client, _, confirm) = (c[0] for c in self.mail.call_args_list)
        self.assertEqual((to, client), ("jraviom@gmail.com", "asha@example.com"))
        self.assertNotIn("\n", subject)
        for text in ("$59", "Will it work?", "+1 555 0100", "pay_1"):
            self.assertIn(text, body)
        self.assertNotIn("Birth", body)
        self.assertIn("11:00 AM (India time)", confirm)
        self.assertNotIn("Jyotishasha", confirm)

    def test_hindi_confirmation_and_owner_email_failure(self):
        self.mail.side_effect = [RuntimeError, None]
        mod.send_booking_emails({**PAYMENT, "amount": 99900, "currency": "INR"}, {**NOTES, "lang": "hi"})
        self.assertIn("₹999 का भुगतान", self.mail.call_args[0][2])

    def test_captured(self):
        with mock.patch.object(mod.threading, "Thread") as thread:
            self.rzp.order.fetch.return_value = {"notes": NOTES}
            self.assertTrue(mod.handle_captured({**PAYMENT, "notes": []}))
            self.assertEqual(thread.call_args[1]["args"][1], NOTES)
            self.rzp.order.fetch.side_effect = RuntimeError
            self.assertTrue(mod.handle_captured({**PAYMENT, "notes": NOTES}))
            thread.reset_mock()
            self.assertFalse(mod.handle_captured({**PAYMENT, "notes": None}))
            self.rzp.order.fetch.side_effect = None
            self.rzp.order.fetch.return_value = {"notes": {"report_slug": "x"}}
            self.assertFalse(mod.handle_captured({**PAYMENT, "notes": NOTES}))
            thread.assert_not_called()


if __name__ == "__main__":
    unittest.main()
