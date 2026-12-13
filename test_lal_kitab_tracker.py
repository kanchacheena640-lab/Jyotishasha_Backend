"""Tests for the Lal Kitab Upay tracker entitlements (redeem / unlock-play / activate / status),
the PDF claim page and the report-delivery hook. sqlite in-memory, no network."""
import io
import json
import logging
import os
import shutil
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest import mock

from flask import Flask

from extensions import db
from models import Order
import modules.models_user  # noqa: F401  (registers AppUser for shared mappers)
from modules.lal_kitab import tracker_claim, tracker_service as svc, tracker_tokens as tokens
from modules.lal_kitab.entitlement_models import AppEntitlement
from modules.models_processed_payments import ProcessedPayment
from modules.payments.google_play_models import GooglePlayVerificationStatus as S
from modules.payments.report_product_registry import ReportProduct
from modules.reviews import rate_limit
from routes.routes_lal_kitab_tracker import routes_lal_kitab_tracker

SECRET = "t" * 20 + "s" * 20  # 40 chars, test only
TOKEN = "a" * 40 + ".b" * 10


def _app():
    app = Flask(__name__)
    app.config.update(SQLALCHEMY_DATABASE_URI="sqlite://", SQLALCHEMY_TRACK_MODIFICATIONS=False, TESTING=True)
    db.init_app(app)
    app.register_blueprint(routes_lal_kitab_tracker)
    with app.app_context():
        db.metadata.create_all(db.engine, tables=[t.__table__ for t in
                                                (AppEntitlement, Order, ProcessedPayment, ReportProduct)])
    return app


class Base(unittest.TestCase):
    def setUp(self):
        self.env = mock.patch.dict(os.environ, {"LK_TOKEN_SECRET": SECRET}, clear=False)
        self.env.start()
        for k in ("LK_CLAIM_IN_PDF", "LK_PLAY_PACKAGE_NAME", "LK_TRACKER_PRODUCT_ID", "REDIS_URL"):
            os.environ.pop(k, None)
        rate_limit.reset_memory_for_tests()
        self.app = _app()
        self.ctx = self.app.app_context()
        self.ctx.push()
        self.client = self.app.test_client()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.ctx.pop()
        self.env.stop()
        rate_limit.reset_memory_for_tests()

    def order(self, product="career_report", status="PAID"):
        o = Order(name="Test User", email="buyer@example.com", phone="9999999999", product=product,
                  status=status, payment_status="paid")
        db.session.add(o)
        db.session.commit()
        return o

    def post(self, path, body, ip="10.0.0.1", raw=None, ctype="application/json"):
        data = raw if raw is not None else json.dumps(body)
        return self.client.post("/api/lal-kitab/tracker/" + path, data=data, content_type=ctype,
                                headers={"X-Forwarded-For": ip})


class TokenAndCodeTests(Base):
    def test_sign_verify_and_tamper(self):
        t = tokens.sign({"ref": "abc", "k": "report", "st": "unused", "exp": None, "iat": 1})
        self.assertEqual(tokens.verify(t)["ref"], "abc")
        body, sig = t.split(".")
        self.assertIsNone(tokens.verify(body + "." + sig[:-2] + ("AA" if sig[-2:] != "AA" else "BB")))
        self.assertIsNone(tokens.verify(t + "x"))
        for bad in (None, 5, "", "a.b.c", "x" * 600, "!!.??"):
            self.assertIsNone(tokens.verify(bad))
        with mock.patch.dict(os.environ, {"LK_TOKEN_SECRET": "u" * 40}):
            self.assertIsNone(tokens.verify(t))  # other secret -> invalid

    def test_fail_closed_without_or_with_short_secret(self):
        for value in ("", "short-secret"):
            with mock.patch.dict(os.environ, {"LK_TOKEN_SECRET": value}):
                self.assertFalse(tokens.configured())
                with self.assertRaises(tokens.TokenConfigError):
                    tokens.sign({"ref": "x"})
                with self.assertRaises(tokens.TokenConfigError):
                    tokens.claim_code_for_order(1)
                r = self.post("redeem", {"code": "ABCDE-FGHJK"})
                self.assertEqual((r.status_code, r.get_json()["err"]), (503, "unavailable"))

    def test_claim_code_is_deterministic_unambiguous_and_secret_bound(self):
        a = tokens.claim_code_for_order(42)
        self.assertEqual(a, tokens.claim_code_for_order(42))
        self.assertNotEqual(a, tokens.claim_code_for_order(43))
        self.assertEqual(len(a), 10)
        self.assertTrue(set(a) <= set(tokens.CODE_ALPHABET))
        self.assertFalse(set("01OIL") & set(tokens.CODE_ALPHABET))
        with mock.patch.dict(os.environ, {"LK_TOKEN_SECRET": "u" * 40}):
            self.assertNotEqual(a, tokens.claim_code_for_order(42))
        self.assertEqual(tokens.normalize_code(" " + tokens.display_code(a).lower() + " "), a)
        for bad in (None, 7, "", "ABCDE", "ABCDE-FGHJ0", "ABCDE-FGHJKL", "x" * 40):
            self.assertIsNone(tokens.normalize_code(bad))

    def test_claim_url(self):
        self.assertEqual(tokens.claim_url("ABCDEFGHJK"),
                         "https://play.google.com/store/apps/details?id=com.lalkitabupay&referrer=lk_claim%3DABCDEFGHJK")


class EntitlementTests(Base):
    def test_one_entitlement_per_order_and_repeat_purchase_gets_another(self):
        o1, o2 = self.order(), self.order()
        r1, c1 = svc.ensure_order_entitlement(o1)
        r1b, c1b = svc.ensure_order_entitlement(o1)
        r2, c2 = svc.ensure_order_entitlement(o2)
        self.assertEqual((r1.id, c1), (r1b.id, c1b))
        self.assertNotEqual(r1.id, r2.id)
        self.assertNotEqual(c1, c2)
        self.assertEqual(AppEntitlement.query.count(), 2)

    def test_table_holds_no_pii_or_plain_code(self):
        o = self.order()
        row, code = svc.ensure_order_entitlement(o)
        values = " ".join(str(getattr(row, c.name)) for c in AppEntitlement.__table__.columns)
        for secret_thing in (code, "buyer@example.com", "9999999999", "Test User"):
            self.assertNotIn(secret_thing, values + " ")
        self.assertEqual(len(row.code_hash), 64)

    def test_report_order_rules(self):
        db.session.add(ReportProduct(report_slug="consult_30", generator="consultation_v1",
                                     **_required_report_product_fields()))
        db.session.commit()
        self.assertTrue(svc.is_report_order(self.order()))
        self.assertFalse(svc.is_report_order(self.order(status="CREATED")))
        self.assertFalse(svc.is_report_order(self.order(product="consult_30")))
        self.assertFalse(svc.is_report_order(None))


def _required_report_product_fields():
    fields = {}
    for col in ReportProduct.__table__.columns:
        if col.name in ("report_slug", "generator") or col.nullable or col.default is not None \
                or col.server_default is not None:
            continue
        fields[col.name] = 1 if str(col.type).upper().startswith(("INT", "NUM", "FLOAT")) else \
            (True if str(col.type).upper() == "BOOLEAN" else "x")
    return fields


class RedeemTests(Base):
    def test_redeem_and_re_redeem_return_same_entitlement(self):
        row, code = svc.ensure_order_entitlement(self.order())
        a = self.post("redeem", {"code": tokens.display_code(code).lower()})
        b = self.post("redeem", {"code": code})
        self.assertEqual(a.status_code, 200)
        self.assertEqual(a.headers["Cache-Control"], "no-store")
        ja, jb = a.get_json(), b.get_json()
        self.assertEqual((ja["state"], ja["kind"], ja["expires_at"]), ("unused", "report", None))
        self.assertEqual(tokens.verify(ja["token"])["ref"], row.id)
        self.assertEqual(tokens.verify(jb["token"])["ref"], row.id)
        self.assertNotIn(code, a.get_data(as_text=True))

    def test_unknown_and_malformed_codes_are_generic(self):
        svc.ensure_order_entitlement(self.order())
        for i, body in enumerate(({"code": "ABCDE-FGHJK"}, {"code": "000"}, {"code": 123})):
            r = self.post("redeem", body, ip=f"10.1.0.{i}")
            self.assertEqual((r.status_code, r.get_json()), (404, {"ok": False, "err": "invalid_code"}))

    def test_brute_force_is_rate_limited_per_ip(self):
        statuses = [self.post("redeem", {"code": "ABCDE-FGHJ%d" % (i % 8 + 2)}).status_code for i in range(14)]
        self.assertEqual(statuses[:10], [404] * 10)
        self.assertEqual(statuses[10:], [429] * 4)
        # even a valid code is refused while limited (limit runs before any lookup)
        _, code = svc.ensure_order_entitlement(self.order())
        self.assertEqual(self.post("redeem", {"code": code}).status_code, 429)
        self.assertEqual(self.post("redeem", {"code": code}, ip="10.9.9.9").status_code, 200)

    def test_global_limit_caps_distributed_guessing(self):
        with mock.patch.dict("routes.routes_lal_kitab_tracker.LIMITS",
                             {"redeem": (("ip", 10, 3600), ("global", 5, 3600))}):
            codes = [self.post("redeem", {"code": "ABCDE-FGHJK"}, ip=f"10.2.{i}.1").status_code for i in range(7)]
        self.assertEqual(codes, [404] * 5 + [429] * 2)

    def test_redeem_cap_and_revoked(self):
        row, code = svc.ensure_order_entitlement(self.order())
        row.redeem_count = svc.MAX_REDEEMS
        db.session.commit()
        r = self.post("redeem", {"code": code})
        self.assertEqual((r.status_code, r.get_json()["err"]), (409, "code_limit"))
        row.redeem_count, row.revoked_at = 0, datetime.utcnow()
        db.session.commit()
        self.assertEqual(self.post("redeem", {"code": code}, ip="10.3.0.1").status_code, 403)

    def test_body_validation(self):
        cases = [
            (dict(raw="not json"), 400), (dict(raw="[1]"), 400), (dict(body={}), 400),
            (dict(body={"code": "ABCDE-FGHJK", "email": "x@y.z"}), 400),
            (dict(body={"code": "ABCDE-FGHJK"}, ctype="text/plain"), 415),
            (dict(raw=json.dumps({"code": "A" * 3000})), 413),
        ]
        for i, (kw, status) in enumerate(cases):
            body = kw.pop("body", None)
            r = self.post("redeem", body, ip=f"10.4.0.{i}", **kw)
            self.assertEqual(r.status_code, status, kw)
            self.assertEqual(r.headers["Cache-Control"], "no-store")
        self.assertEqual(self.client.get("/api/lal-kitab/tracker/redeem").status_code, 405)


class ActivateStatusTests(Base):
    def _token(self):
        _, code = svc.ensure_order_entitlement(self.order())
        return self.post("redeem", {"code": code}, ip="10.5.0.1").get_json()["token"]

    def test_activation_is_idempotent_and_runs_50_days(self):
        t = self._token()
        a = self.post("activate", {"token": t}).get_json()
        b = self.post("activate", {"token": t}).get_json()
        self.assertEqual(a["state"], "active")
        self.assertEqual((a["activated_at"], a["expires_at"]), (b["activated_at"], b["expires_at"]))
        start = datetime.fromisoformat(a["activated_at"][:-1])
        self.assertEqual(datetime.fromisoformat(a["expires_at"][:-1]) - start, timedelta(days=50))
        self.assertEqual(a["days_left"], 50)
        self.assertEqual(tokens.verify(a["token"])["st"], "active")
        self.assertIsNotNone(tokens.verify(a["token"])["exp"])
        # re-redeeming the code later never restarts the 50 days
        row = AppEntitlement.query.one()
        _, code = svc.ensure_order_entitlement(db.session.get(Order, 1))
        again = self.post("redeem", {"code": code}, ip="10.5.0.2").get_json()
        self.assertEqual(again["activated_at"], a["activated_at"])
        self.assertEqual(row.activated_at.replace(microsecond=0).isoformat() + "Z", a["activated_at"])

    def test_expiry_after_50_days(self):
        t = self._token()
        self.post("activate", {"token": t})
        later = datetime.utcnow() + timedelta(days=50, seconds=1)
        with mock.patch.object(svc, "_now", return_value=later):
            s = self.post("status", {"token": t}).get_json()
            self.assertEqual((s["state"], s["days_left"]), ("expired", None))
            r = self.post("activate", {"token": t})
            self.assertEqual((r.status_code, r.get_json()["err"]), (410, "expired"))
        with mock.patch.object(svc, "_now", return_value=later - timedelta(days=1)):
            self.assertEqual(self.post("status", {"token": t}).get_json()["state"], "active")

    def test_status_states_and_bad_tokens(self):
        t = self._token()
        self.assertEqual(self.post("status", {"token": t}).get_json()["state"], "unused")
        AppEntitlement.query.one().revoked_at = datetime.utcnow()
        db.session.commit()
        self.assertEqual(self.post("status", {"token": t}).get_json()["state"], "revoked")
        self.assertEqual(self.post("activate", {"token": t}).status_code, 403)
        forged = tokens.sign({"ref": "missing-row"})
        for bad in (forged, "abc", t[:-3] + "AAA"):
            r = self.post("status", {"token": bad})
            self.assertEqual((r.status_code, r.get_json()["err"]), (401, "token_invalid"))

    def test_concurrent_style_double_activation_keeps_first_time(self):
        row, _ = svc.ensure_order_entitlement(self.order())
        first = svc.activate(row).activated_at
        with mock.patch.object(svc, "_now", return_value=datetime.utcnow() + timedelta(days=3)):
            self.assertEqual(svc.activate(row).activated_at, first)


class FakeProvider:
    def __init__(self, status=S.VERIFIED, state=0):
        self.status, self.state, self.calls = status, state, []

    def verify_product_purchase(self, **kw):
        self.calls.append(kw)
        return SimpleNamespace(verification_status=self.status, purchase_state=self.state,
                               purchase_time=datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc))


class UnlockPlayTests(Base):
    def body(self, kind="tracker_50", product="lk_tracker_50d", token=TOKEN):
        return {"purchase_token": token, "product_id": product, "kind": kind}

    def test_tracker_purchase_verified_once_per_token(self):
        fake = FakeProvider()
        with mock.patch("modules.payments.google_play_provider.GooglePlayProvider", return_value=fake):
            a = self.post("unlock-play", self.body()).get_json()
            b = self.post("unlock-play", self.body()).get_json()
            c = self.post("unlock-play", self.body(token="c" * 40)).get_json()
        self.assertEqual((a["kind"], a["state"]), ("tracker_50", "unused"))
        self.assertEqual(tokens.verify(a["token"])["ref"], tokens.verify(b["token"])["ref"])
        self.assertNotEqual(tokens.verify(a["token"])["ref"], tokens.verify(c["token"])["ref"])
        self.assertEqual(fake.calls[0]["package_name"], "com.lalkitabupay")
        row = db.session.get(AppEntitlement, tokens.verify(a["token"])["ref"])
        self.assertEqual(row.purchased_at, datetime(2026, 12, 1, 10, 0))
        self.assertNotIn(TOKEN, " ".join(str(getattr(row, col.name)) for col in AppEntitlement.__table__.columns))

    def test_google_outcomes(self):
        cases = [(S.INVALID_TOKEN, None, 400, "purchase_invalid"), (S.NOT_FOUND, None, 400, "purchase_invalid"),
                 (S.NETWORK_ERROR, None, 503, "play_unavailable"), (S.AUTH_ERROR, None, 503, "play_unavailable"),
                 (S.VERIFIED, 2, 409, "purchase_pending"), (S.VERIFIED, 1, 400, "purchase_canceled")]
        for i, (status, state, code, err) in enumerate(cases):
            with mock.patch("modules.payments.google_play_provider.GooglePlayProvider",
                            return_value=FakeProvider(status, state)):
                r = self.post("unlock-play", self.body(), ip=f"10.6.0.{i}")
            self.assertEqual((r.status_code, r.get_json()["err"]), (code, err), status)
        self.assertEqual(AppEntitlement.query.count(), 0)

    def test_refund_revokes_existing_tracker(self):
        with mock.patch("modules.payments.google_play_provider.GooglePlayProvider", return_value=FakeProvider()):
            t = self.post("unlock-play", self.body()).get_json()["token"]
        with mock.patch("modules.payments.google_play_provider.GooglePlayProvider",
                        return_value=FakeProvider(S.VERIFIED, 1)):
            self.assertEqual(self.post("unlock-play", self.body()).status_code, 400)
        self.assertEqual(self.post("status", {"token": t}).get_json()["state"], "revoked")

    def test_wrong_product_or_kind_rejected_without_google_call(self):
        fake = FakeProvider()
        with mock.patch("modules.payments.google_play_provider.GooglePlayProvider", return_value=fake):
            for i, body in enumerate((self.body(product="other_product"), self.body(kind="gift"),
                                      self.body(token="bad token!"), {"purchase_token": TOKEN})):
                self.assertEqual(self.post("unlock-play", body, ip=f"10.7.0.{i}").status_code, 400)
        self.assertEqual(fake.calls, [])

    def test_report_purchase_uses_ledger_and_matches_pdf_code_entitlement(self):
        r = self.post("unlock-play", self.body(kind="report", product="career_report"))
        self.assertEqual((r.status_code, r.get_json()["err"]), (409, "not_ready"))
        o = self.order()
        db.session.add(ProcessedPayment(provider="GOOGLE_PLAY", payment_id=TOKEN, order_id=o.id,
                                        **_required_ledger_fields()))
        db.session.commit()
        a = self.post("unlock-play", self.body(kind="report", product="career_report")).get_json()
        _, code = svc.ensure_order_entitlement(o)
        b = self.post("redeem", {"code": code}).get_json()
        self.assertEqual(tokens.verify(a["token"])["ref"], tokens.verify(b["token"])["ref"])
        self.assertEqual(AppEntitlement.query.count(), 1)

    def test_rate_limit(self):
        with mock.patch("modules.payments.google_play_provider.GooglePlayProvider", return_value=FakeProvider()):
            statuses = [self.post("unlock-play", self.body()).status_code for _ in range(22)]
        self.assertEqual(statuses.count(429), 2)


def _required_ledger_fields():
    fields = {}
    for col in ProcessedPayment.__table__.columns:
        if col.name in ("id", "provider", "payment_id", "order_id") or col.nullable or col.primary_key \
                or col.default is not None or col.server_default is not None:
            continue
        fields[col.name] = "x"
    return fields


class LoggingTests(Base):
    def test_no_codes_tokens_or_pii_in_logs(self):
        o = self.order()
        _, code = svc.ensure_order_entitlement(o)
        with self.assertLogs(level=logging.DEBUG) as logs:
            logging.getLogger("probe").debug("start")
            t = self.post("redeem", {"code": code}).get_json()["token"]
            self.post("activate", {"token": t})
            with mock.patch.object(svc, "redeem", side_effect=RuntimeError("buyer@example.com " + code)):
                self.assertEqual(self.post("redeem", {"code": code}).get_json()["err"], "server")
        text = "\n".join(logs.output)
        for leak in (code, t, "buyer@example.com", "9999999999"):
            self.assertNotIn(leak, text)


class ClaimPdfTests(Base):
    def setUp(self):
        super().setUp()
        self.dir = tempfile.mkdtemp()
        self.pdf = os.path.join(self.dir, "report.pdf")
        from weasyprint import HTML
        HTML(string="<h1>Sample Report</h1><p>Page one.</p>").write_pdf(self.pdf)

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)
        super().tearDown()

    def pages(self):
        from pypdf import PdfReader
        return PdfReader(self.pdf).pages

    def test_claim_page_present_when_enabled_and_appended_once(self):
        o = self.order()
        os.environ["LK_CLAIM_IN_PDF"] = "1"
        self.assertTrue(tracker_claim.attach_tracker_claim(o, self.pdf))
        self.assertFalse(tracker_claim.attach_tracker_claim(o, self.pdf))  # re-delivery: no second page
        pages = self.pages()
        self.assertEqual(len(pages), 2)
        text = pages[-1].extract_text()
        code = tokens.claim_code_for_order(o.id)
        self.assertIn(tokens.display_code(code), text)
        self.assertIn("Free 50-day Lal Kitab Upay Tracker", text)
        links = [a.get_object()["/A"]["/URI"] for a in pages[-1].get("/Annots", [])]
        self.assertIn(tokens.claim_url(code), links)
        self.assertIn("Sample Report", pages[0].extract_text())
        self.assertEqual(AppEntitlement.query.count(), 1)
        self.assertEqual([f for f in os.listdir(self.dir)], ["report.pdf"])  # no temp leftovers

    def test_flag_off_creates_entitlement_but_leaves_pdf_untouched(self):
        before = open(self.pdf, "rb").read()
        self.assertFalse(tracker_claim.attach_tracker_claim(self.order(), self.pdf))
        self.assertEqual(open(self.pdf, "rb").read(), before)
        self.assertEqual(AppEntitlement.query.count(), 1)

    def test_no_secret_or_non_report_does_nothing(self):
        os.environ["LK_CLAIM_IN_PDF"] = "1"
        with mock.patch.dict(os.environ, {"LK_TOKEN_SECRET": ""}):
            self.assertFalse(tracker_claim.attach_tracker_claim(self.order(), self.pdf))
        self.assertFalse(tracker_claim.attach_tracker_claim(self.order(status="FAILED"), self.pdf))
        self.assertEqual(len(self.pages()), 1)
        self.assertEqual(AppEntitlement.query.count(), 0)

    def test_broken_pdf_never_raises(self):
        os.environ["LK_CLAIM_IN_PDF"] = "1"
        with open(self.pdf, "wb") as fh:
            fh.write(b"%PDF-1.7\nreport")
        self.assertFalse(tracker_claim.attach_tracker_claim(self.order(), self.pdf))
        self.assertEqual(open(self.pdf, "rb").read(), b"%PDF-1.7\nreport")

    def test_delivery_hook_adds_page_before_email(self):
        from modules.payments import report_delivery_service as rds
        o = self.order()
        os.environ["LK_CLAIM_IN_PDF"] = "1"
        sent = {}

        def fake_send(*args, **kwargs):
            from pypdf import PdfReader
            sent["pages"] = len(PdfReader(self.pdf).pages)
            return True
        with mock.patch.object(rds, "review_links_enabled", return_value=False):
            try:
                rds.deliver_generated_report(o.id, self.pdf, send_email_fn=fake_send)
            except Exception:
                pass  # columns this sqlite Order may lack are irrelevant; the hook ran before send
        self.assertEqual(sent.get("pages"), 2)

    def test_real_lal_kitab_report_pdf_gets_claim_page(self):
        """An existing paid report (Lal Kitab, en + hi) still renders, keeps all its pages and
        gets exactly one claim page at the end."""
        from full_kundali_api import calculate_full_kundali
        from kundali_chart_generator import generate_kundali_drawing
        from pdf_generator_weasy import generate_pdf_report_weasy
        from test_lal_kitab_report import build_lal_kitab_evidence, fake_narrative, pdf_components
        k = calculate_full_kundali("Asha", "1990-05-10", "10:30", 28.6139, 77.2090, language="en")
        ev = build_lal_kitab_evidence(k)
        os.environ["LK_CLAIM_IN_PDF"] = "1"
        for lang in ("en", "hi"):
            generate_pdf_report_weasy(
                output_path=self.pdf, user_info={"name": "Asha", "dob": "1990-05-10", "tob": "10:30", "pob": "Delhi"},
                summary_blocks={}, gpt_response=fake_narrative(lang),
                kundali_drawing=generate_kundali_drawing(
                    planets=[{"name": p["planet"], "house": p["house"]} for p in ev["placements"]], lagna_rashi=1),
                used_placeholders=[], product="lal_kitab_report", language=lang, **pdf_components(ev, lang))
            before = [p.extract_text() for p in self.pages()]
            o = self.order(product="lal_kitab_report")
            self.assertTrue(tracker_claim.attach_tracker_claim(o, self.pdf))
            after = self.pages()
            self.assertEqual(len(after), len(before) + 1)
            self.assertEqual([p.extract_text() for p in after[:-1]], before)
            self.assertIn(tokens.display_code(tokens.claim_code_for_order(o.id)), after[-1].extract_text())
            if lang == "hi":
                shutil.copy(self.pdf, os.path.join(tempfile.gettempdir(), "lk_tracker_claim_sample.pdf"))


class MigrationTests(unittest.TestCase):
    def test_upgrade_and_downgrade_are_additive(self):
        import importlib.util
        import sqlalchemy as sa
        from alembic.migration import MigrationContext
        from alembic.operations import Operations
        path = os.path.join(os.path.dirname(__file__), "migrations", "versions", "a8d4e2c6b9f3_add_app_entitlements.py")
        spec = importlib.util.spec_from_file_location("mig", path)
        mig = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mig)
        self.assertEqual(mig.down_revision, "f6c9e2b4d8a1")
        engine = sa.create_engine("sqlite://")
        with engine.begin() as conn:
            conn.execute(sa.text("CREATE TABLE orders (id INTEGER PRIMARY KEY)"))
            with mock.patch.object(mig, "op", Operations(MigrationContext.configure(conn))):
                mig.upgrade()
                names = set(sa.inspect(conn).get_table_names())
                self.assertEqual(names, {"orders", "app_entitlements"})
                uniques = {u["name"] for u in sa.inspect(conn).get_unique_constraints("app_entitlements")}
                self.assertTrue({"uq_app_entitlements_source_hash", "uq_app_entitlements_code_hash"} <= uniques)
                mig.downgrade()
                self.assertEqual(set(sa.inspect(conn).get_table_names()), {"orders"})


if __name__ == "__main__":
    unittest.main()
