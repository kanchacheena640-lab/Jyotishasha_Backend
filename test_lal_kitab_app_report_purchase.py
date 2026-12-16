"""Lal Kitab Upay app: Play report purchases (own package + own product ids)."""
import os
import unittest
from unittest.mock import patch

from flask import Flask

os.environ.setdefault("OPENAI_API_KEY", "sk-local-test-unused")

from config.google_play_report_products import (
    PLAY_PRODUCT_AMOUNT_PAISE, STANDARD_REPORT_PRODUCT_ID, accepted_report_product_ids,
)
from modules.payments.payment_models import PaymentStatus, PaymentVerificationResult, PaymentProviderType
from routes.routes_google_report_confirm import routes_google_report_confirm


def body(**extra):
    data = dict(product="lal_kitab_report", name="Test", email="test@example.invalid", dob="1990-11-03",
                tob="10:00", pob="Delhi", latitude="28.6", longitude="77.2",
                purchase_token="tok_abc123", product_id="lk_report199")
    data.update(extra)
    return data


class ProductRules(unittest.TestCase):
    def test_lk_report_199_accepts_only_its_app_product(self):
        self.assertEqual(accepted_report_product_ids("lal_kitab_report", 199, "standard_v1"), {"lk_report199"})

    def test_varshphal_keeps_standard_ids_and_adds_app_product(self):
        self.assertEqual(accepted_report_product_ids("lal_kitab_varshphal_2027", 99, "standard_v1"),
                         {STANDARD_REPORT_PRODUCT_ID, "reports51", "lk_varshphal99"})

    def test_amounts(self):
        self.assertEqual(PLAY_PRODUCT_AMOUNT_PAISE["lk_report199"], 19900)
        self.assertEqual(PLAY_PRODUCT_AMOUNT_PAISE["lk_varshphal99"], 9900)

    def test_other_199_report_still_rejected(self):
        with self.assertRaises(ValueError):
            accepted_report_product_ids("career_report", 199, "standard_v1")

    def test_cross_lk_products_not_accepted(self):
        self.assertNotIn("lk_varshphal99", accepted_report_product_ids("lal_kitab_report", 199, "standard_v1"))
        self.assertNotIn("lk_report199", accepted_report_product_ids("lal_kitab_varshphal_2027", 99, "standard_v1"))


class RoutePackage(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)
        self.app.register_blueprint(routes_google_report_confirm)

    def _post(self, data):
        with patch("routes.routes_google_report_confirm.PaymentService") as svc:
            svc.return_value.process_payment.return_value = PaymentVerificationResult(
                status=PaymentStatus.VERIFIED, provider=PaymentProviderType.GOOGLE_PLAY, reference="r",
                verified=True, message="ok", raw_payload={"order_id": 7, "task_id": None})
            resp = self.app.test_client().post("/api/reports/google/confirm", json=data)
            req = svc.return_value.process_payment.call_args.args[0] if svc.return_value.process_payment.called else None
        return resp, req

    def test_lk_app_uses_server_side_package(self):
        resp, req = self._post(body(app="lal_kitab_upay"))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.get_json()["order_id"], 7)
        self.assertEqual(req.metadata["package_name"], "com.lalkitabupay")
        self.assertEqual(req.metadata["product_id"], "lk_report199")

    def test_no_app_keeps_main_package_default(self):
        _, req = self._post(body())
        self.assertNotIn("package_name", req.metadata)

    def test_unknown_app_rejected(self):
        resp, req = self._post(body(app="com.evil"))
        self.assertEqual(resp.status_code, 400)
        self.assertIsNone(req)


if __name__ == "__main__":
    unittest.main()
