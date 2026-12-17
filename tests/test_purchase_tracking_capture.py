import sqlite3
import unittest

from modules.payments.purchase_tracking_capture import CAPTURE_SQL, PREVIEW_SQL, parse_cutover


class CaptureTest(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.addCleanup(self.conn.close)
        self.conn.executescript("""
        CREATE TABLE orders (
          id INTEGER PRIMARY KEY, product TEXT, payment_status TEXT, status TEXT,
          razorpay_payment_id TEXT, razorpay_order_id TEXT, amount_paise INTEGER,
          currency TEXT NOT NULL DEFAULT 'INR');
        CREATE TABLE processed_payments (
          order_id INTEGER, provider TEXT, payment_id TEXT, reference TEXT, created_at TEXT);
        CREATE TABLE report_products (report_slug TEXT, currency TEXT, generator TEXT);
        CREATE TABLE order_attributions (
          order_id INTEGER UNIQUE, consent_analytics BOOLEAN, consent_advertising BOOLEAN);
        CREATE TABLE purchase_capture_watermark (id INTEGER PRIMARY KEY, starts_at_utc TEXT);
        CREATE TABLE purchase_tracking_outbox (
          order_id INTEGER PRIMARY KEY, transaction_id TEXT UNIQUE,
          paid_at_utc TEXT, amount_paise INTEGER, currency TEXT, report_slug TEXT,
          analytics_consent BOOLEAN, advertising_consent BOOLEAN);
        INSERT INTO report_products VALUES ('horoscope', 'INR', 'standard_v1');
        INSERT INTO purchase_capture_watermark VALUES (1, '2026-12-15 08:00:00');
        """)
        self.params = dict(go_live_utc="2026-12-15 08:00:00", now_utc="2026-12-15 11:00:00", batch=100)

    def order(self, i, when="2026-12-15 10:00:00", state="PAID",
              provider="RAZORPAY", claim_payment=None, claim_reference=None, amount=9900,
              product="horoscope", currency="INR"):
        self.conn.execute("INSERT INTO orders VALUES (?,?,?,?,?,?,?,?)",
                          (i,product,state,state,f"pay_{i}",f"order_{i}",amount,currency))
        self.conn.execute("INSERT INTO processed_payments VALUES (?,?,?,?,?)",
                          (i,provider,claim_payment or f"pay_{i}",claim_reference or f"order_{i}",when))

    def capture(self):
        return self.conn.execute(CAPTURE_SQL, self.params).rowcount

    def test_server_only_capture_and_duplicate_claim_poll(self):
        self.order(12)
        self.assertEqual(self.conn.execute(PREVIEW_SQL, self.params).fetchone(), (1,))
        self.assertEqual(self.capture(), 1)
        self.assertEqual(self.capture(), 0)
        self.assertEqual(self.conn.execute("SELECT transaction_id,amount_paise,analytics_consent,advertising_consent FROM purchase_tracking_outbox").fetchone(),
                         ("ord_12",9900,None,None))

    def test_usd_order_captured_with_its_own_currency(self):
        self.order(77, amount=1900, currency="USD")
        self.order(78, amount=9900, currency="EUR")
        self.assertEqual(self.capture(), 1)
        self.assertEqual(self.conn.execute("SELECT order_id,amount_paise,currency FROM purchase_tracking_outbox").fetchall(),
                         [(77,1900,"USD")])

    def test_fence_cannot_replay_historical_orders_even_with_older_argument(self):
        self.order(408, "2026-12-14 02:04:44")
        self.order(413, "2026-12-14 14:48:39")
        self.order(414, "2026-12-15 10:09:01")
        self.params["go_live_utc"] = "2026-12-14 00:00:00"
        self.assertEqual(self.capture(), 1)
        self.assertEqual(self.conn.execute("SELECT order_id FROM purchase_tracking_outbox").fetchall(), [(414,)])

    def test_live_cutoff_and_batch_only_select_new_eligible_rows(self):
        self.order(10, "2026-12-15 09:00:00")
        self.order(5, "2026-12-15 10:00:00")
        self.order(30, "2026-12-15 10:20:00")
        self.params["go_live_utc"] = "2026-12-15 09:30:00"
        self.params["batch"] = 1
        self.assertEqual([self.capture(), self.capture(), self.capture()], [1, 1, 0])
        self.assertEqual(self.conn.execute("SELECT order_id FROM purchase_tracking_outbox ORDER BY order_id").fetchall(), [(5,), (30,)])

    def test_invalid_claim_pending_and_non_eligible_orders_never_captured(self):
        self.order(1,state="PAYMENT_PENDING")
        self.order(2,claim_payment="pay_wrong")
        self.order(3,provider="GOOGLE_PLAY")
        self.order(4,claim_reference="order_wrong")
        self.order(5,amount=0)
        self.order(6,product="unregistered")
        self.assertEqual(self.capture(), 0)

    def test_explicit_denial_not_coerced_to_grant(self):
        self.order(13)
        self.conn.execute("INSERT INTO order_attributions VALUES (13,0,1)")
        self.assertEqual(self.capture(), 1)
        self.assertEqual(self.conn.execute("SELECT analytics_consent, advertising_consent FROM purchase_tracking_outbox").fetchone(),
                         (0,1))

    def test_cutoff_uses_explicit_timezone(self):
        self.assertEqual(parse_cutover("2026-12-15T15:30:00+05:30").isoformat(), "2026-12-15T10:00:00")
        with self.assertRaises(Exception):
            parse_cutover("2026-12-15T15:30:00")


if __name__ == "__main__":
    unittest.main()
