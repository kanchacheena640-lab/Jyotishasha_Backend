"""Meta Conversions API Purchase sender (modules/payments/meta_capi.py) and
the consent-gated match keys on order_attributions (order_attribution.py).

Runs on in-memory SQLite with only the tables it touches; no network
(the HTTP post is a fake), no real token.
"""

import hashlib
import json
import os
import sys
import unittest
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from flask import Flask  # noqa: E402

from extensions import db  # noqa: E402
import modules.models_user  # noqa: E402,F401  (registers AppUser for mapper configuration)
from models import MetaCapiDelivery, Order, OrderAttribution  # noqa: E402
from modules.models_processed_payments import ProcessedPayment  # noqa: E402
from modules.payments import meta_capi  # noqa: E402
from modules.payments.order_attribution import (  # noqa: E402
    advertising_identifiers_allowed, sanitize_meta_match_keys,
)
from modules.payments.report_product_registry import ReportProduct  # noqa: E402

FBP = "fb.1.1765800000000.1234567890"
FBC = "fb.1.1765800000000.IwAR_abc-DEF.123"


def sha(v):
    return hashlib.sha256(v.encode()).hexdigest()


class FakeResp:
    def __init__(self, status, payload):
        self.status_code = status
        self._payload = payload

    def json(self):
        return self._payload


class PureHelpers(unittest.TestCase):
    def test_phone_normalization(self):
        self.assertEqual(meta_capi.normalize_phone("98765 43210"), "919876543210")
        self.assertEqual(meta_capi.normalize_phone("+91-98765-43210"), "919876543210")
        self.assertEqual(meta_capi.normalize_phone("09876543210"), "919876543210")
        self.assertIsNone(meta_capi.normalize_phone("12345"))
        self.assertIsNone(meta_capi.normalize_phone(None))

    def test_email_normalization(self):
        self.assertEqual(meta_capi.normalize_email("  A.B@Example.COM "), "a.b@example.com")
        self.assertIsNone(meta_capi.normalize_email("not-an-email"))

    def test_qa_phone(self):
        self.assertTrue(meta_capi.is_qa_phone("+91 99999 99999"))
        self.assertFalse(meta_capi.is_qa_phone("9876543210"))

    def test_event_shape_and_hashing(self):
        ev = meta_capi.build_purchase_event(
            order_id=415, product="marriage_report", amount_paise=9900, currency="INR",
            email="Buyer@Mail.com", phone="9876543210", event_time=datetime(2026, 12, 15, 5, 8, 20),
            landing_page="/reports/marriage_report", fbc=FBC, fbp=FBP,
            client_ip_address="1.2.3.4", client_user_agent="UA",
        )
        self.assertEqual(ev["event_name"], "Purchase")
        self.assertEqual(ev["event_id"], "ord_415")  # same as the browser transaction_id
        self.assertEqual(ev["action_source"], "website")
        self.assertEqual(ev["event_source_url"], "https://www.jyotishasha.com/reports/marriage_report")
        self.assertEqual(ev["custom_data"], {"value": 99.0, "currency": "INR", "content_ids": ["marriage_report"],
                                             "content_type": "product", "order_id": "ord_415"})
        ud = ev["user_data"]
        self.assertEqual(ud["em"], [sha("buyer@mail.com")])
        self.assertEqual(ud["ph"], [sha("919876543210")])
        self.assertEqual(ud["country"], [sha("in")])
        self.assertEqual((ud["fbc"], ud["fbp"], ud["client_ip_address"], ud["client_user_agent"]), (FBC, FBP, "1.2.3.4", "UA"))
        raw = json.dumps(ev)
        self.assertNotIn("Buyer@Mail.com", raw)
        self.assertNotIn("9876543210\"", raw)

    def test_config_requires_all_settings(self):
        base = {"META_CAPI_ENABLED": "true", "META_PIXEL_ID": "2222845801624266",
                "META_CAPI_ACCESS_TOKEN": "tok", "META_CAPI_GO_LIVE_UTC": "2026-12-16T00:00:00Z"}
        self.assertIsNotNone(meta_capi.config_from_env(base))
        for key in base:
            env = dict(base)
            env.pop(key)
            self.assertIsNone(meta_capi.config_from_env(env), key)
        self.assertIsNone(meta_capi.config_from_env(dict(base, META_CAPI_ENABLED="false")))
        self.assertIsNone(meta_capi.config_from_env(dict(base, META_CAPI_GO_LIVE_UTC="2026-12-16")))

    def test_post_events_token_in_body_not_url(self):
        seen = {}

        def fake_post(url, data, timeout):
            seen.update(url=url, data=data)
            return FakeResp(200, {"events_received": 1})

        cfg = {"pixel_id": "1", "token": "SECRET", "graph_version": "v25.0", "test_event_code": "TEST1"}
        self.assertEqual(meta_capi.post_events(cfg, [{"a": 1}], http_post=fake_post), (200, 1, None))
        self.assertNotIn("SECRET", seen["url"])
        self.assertEqual(seen["data"]["access_token"], "SECRET")
        self.assertEqual(seen["data"]["test_event_code"], "TEST1")

    def test_post_events_error_is_short(self):
        def fake_post(url, data, timeout):
            return FakeResp(400, {"error": {"code": 190, "error_subcode": 463, "message": "token expired"}})
        status, received, err = meta_capi.post_events(
            {"pixel_id": "1", "token": "t", "graph_version": "v25.0"}, [], http_post=fake_post)
        self.assertEqual((status, received), (400, None))
        self.assertIn("190", err)


class MatchKeyConsent(unittest.TestCase):
    raw = {"meta_browser": {"fbp": FBP, "fbc": FBC}}
    client = {"ip": "203.0.113.9, 10.0.0.1", "user_agent": "Mozilla/5.0\x00"}

    def test_rule_matches_browser(self):
        self.assertTrue(advertising_identifiers_allowed("NORMAL", None))
        self.assertTrue(advertising_identifiers_allowed("US_PRIVACY", None))
        self.assertFalse(advertising_identifiers_allowed("EUROPE_CONSENT", None))
        self.assertFalse(advertising_identifiers_allowed(None, None))
        self.assertTrue(advertising_identifiers_allowed("EUROPE_CONSENT", True))
        self.assertFalse(advertising_identifiers_allowed("NORMAL", False))

    def test_allowed_keeps_real_values(self):
        keys = sanitize_meta_match_keys(self.raw, self.client, policy="NORMAL", advertising=None)
        self.assertEqual(keys, {"fbp": FBP, "fbc": FBC, "client_ip_address": "203.0.113.9",
                                "client_user_agent": "Mozilla/5.0"})

    def test_denied_stores_nothing(self):
        keys = sanitize_meta_match_keys(self.raw, self.client, policy="NORMAL", advertising=False)
        self.assertEqual(set(keys.values()), {None})

    def test_malformed_cookies_dropped(self):
        keys = sanitize_meta_match_keys({"meta_browser": {"fbp": "fb.1.x.y", "fbc": "abc"}},
                                        {"ip": "not-an-ip"}, policy="NORMAL", advertising=None)
        self.assertEqual((keys["fbp"], keys["fbc"], keys["client_ip_address"]), (None, None, None))


class Sender(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)
        self.app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite://"
        db.init_app(self.app)
        self.ctx = self.app.app_context()
        self.ctx.push()
        for model in (Order, OrderAttribution, MetaCapiDelivery, ProcessedPayment, ReportProduct):
            model.__table__.create(db.engine, checkfirst=True)
        db.session.add(ReportProduct(report_slug="marriage_report", name="Marriage Report", price=99, currency="INR",
                                     active=True, generator="standard_v1", prompt_template_id="x"))
        db.session.commit()
        self.cfg = {"pixel_id": "1", "token": "t", "graph_version": "v25.0", "test_event_code": None,
                    "go_live_utc": datetime.utcnow() - timedelta(days=1)}
        self.posts = []

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.ctx.pop()

    def fake_post(self, status=200, received=1):
        def _post(url, data, timeout):
            self.posts.append(json.loads(data["data"]))
            return FakeResp(status, {"events_received": received} if status == 200 else {"error": {"code": 1}})
        return _post

    def make_order(self, oid=415, phone="9876543210", paid_ago=timedelta(minutes=5), policy="NORMAL",
                   advertising=None, attribution=True):
        db.session.add(Order(id=oid, name="N", email="b@m.com", phone=phone, product="marriage_report",
                             status="PAID", payment_status="PAID", amount_paise=9900,
                             razorpay_order_id=f"order_{oid}", razorpay_payment_id=f"pay_{oid}"))
        db.session.add(ProcessedPayment(provider="RAZORPAY", payment_id=f"pay_{oid}", reference=f"order_{oid}",
                                        order_id=oid, created_at=datetime.utcnow() - paid_ago))
        if attribution:
            db.session.add(OrderAttribution(order_id=oid, attribution_type="latest_click", fbclid="IwAR",
                                            landing_page="/reports/marriage_report", consent_geo_policy=policy,
                                            consent_advertising=advertising, fbc=FBC, fbp=FBP))
        db.session.commit()

    def test_sends_once_and_never_again(self):
        self.make_order()
        self.assertEqual(meta_capi.send_purchase_for_order(415, config=self.cfg, http_post=self.fake_post()), "sent")
        self.assertEqual(meta_capi.send_purchase_for_order(415, config=self.cfg, http_post=self.fake_post()), "sent")
        self.assertEqual(len(self.posts), 1)
        ev = self.posts[0][0]
        self.assertEqual((ev["event_id"], ev["user_data"]["fbc"]), ("ord_415", FBC))
        row = db.session.get(MetaCapiDelivery, 415)
        self.assertEqual((row.status, row.attempts, row.events_received), ("sent", 1, 1))

    def test_failure_is_retried_then_capped(self):
        self.make_order()
        for _ in range(meta_capi.MAX_ATTEMPTS):
            self.assertEqual(meta_capi.send_purchase_for_order(415, config=self.cfg, http_post=self.fake_post(500)), "failed")
        self.assertEqual(meta_capi.send_purchase_for_order(415, config=self.cfg, http_post=self.fake_post()), "attempts_exhausted")
        self.assertEqual(len(self.posts), meta_capi.MAX_ATTEMPTS)

    def test_consent_denied_is_skipped_without_sending(self):
        self.make_order(advertising=False)
        self.assertEqual(meta_capi.send_purchase_for_order(415, config=self.cfg, http_post=self.fake_post()), "skipped")
        self.make_order(oid=416, policy="EUROPE_CONSENT")
        self.assertEqual(meta_capi.send_purchase_for_order(416, config=self.cfg, http_post=self.fake_post()), "skipped")
        self.make_order(oid=417, attribution=False)
        self.assertEqual(meta_capi.send_purchase_for_order(417, config=self.cfg, http_post=self.fake_post()), "skipped")
        self.assertEqual(self.posts, [])

    def test_history_qa_and_disabled_never_send(self):
        self.make_order(oid=408, paid_ago=timedelta(days=2))  # before go-live
        self.assertEqual(meta_capi.send_purchase_for_order(408, config=self.cfg, http_post=self.fake_post()), "before_go_live")
        self.make_order(oid=500, phone="+91 99999 99999")
        self.assertEqual(meta_capi.send_purchase_for_order(500, config=self.cfg, http_post=self.fake_post()), "qa_order")
        self.make_order(oid=501)
        old_env = os.environ.pop("META_CAPI_ENABLED", None)
        try:
            self.assertEqual(meta_capi.send_purchase_for_order(501, http_post=self.fake_post()), "disabled")
        finally:
            if old_env is not None:
                os.environ["META_CAPI_ENABLED"] = old_env
        self.assertEqual(self.posts, [])

    def test_unpaid_order_never_sends(self):
        db.session.add(Order(id=420, name="N", email="b@m.com", product="marriage_report", status="PENDING",
                             payment_status="PAYMENT_PENDING", amount_paise=9900, razorpay_order_id="order_420"))
        db.session.commit()
        self.assertEqual(meta_capi.send_purchase_for_order(420, config=self.cfg, http_post=self.fake_post()), "not_paid")
        self.assertEqual(self.posts, [])


if __name__ == "__main__":
    unittest.main()
