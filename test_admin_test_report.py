"""Admin free test report: POST /admin/api/test-report (no DB; collaborators mocked)."""
import os
import unittest
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("FCM_SERVICE_ACCOUNT_JSON", '{"project_id": "local-test"}')
os.environ.setdefault("OPENAI_API_KEY", "sk-local-test-unused")
os.environ.setdefault("ADMIN_BRIDGE_SECRET", "test-bridge-secret-123456789012345")

from flask import Flask
from flask_jwt_extended import JWTManager

import routes.admin_orders as admin_orders
from modules.payments.order_service import OrderValidationError

KEY = {"X-Admin-Bridge-Key": os.environ["ADMIN_BRIDGE_SECRET"]}
BODY = {"report_slug": "baby_janam_kundali_report", "name": "Test Baby", "email": "owner@example.com",
        "dob": "2026-11-20", "tob": "10:30", "pob": "Lucknow", "latitude": "26.85", "longitude": "80.95",
        "language": "hi"}


def make_client():
    app = Flask(__name__)
    app.config["JWT_SECRET_KEY"] = "x" * 32
    JWTManager(app)
    app.register_blueprint(admin_orders.admin_orders_bp)
    return app.test_client()


class AdminTestReportTests(unittest.TestCase):
    def setUp(self):
        self.client = make_client()
        self.product = SimpleNamespace(report_slug="baby_janam_kundali_report", active=True, generator="standard_v1")
        q = mock.patch("modules.payments.report_product_registry.ReportProduct")
        self.query = q.start().query; self.addCleanup(q.stop)
        self.query.get.return_value = self.product
        v = mock.patch("modules.payments.order_service.validate_report_order_fields")
        self.validate = v.start(); self.addCleanup(v.stop)
        c = mock.patch("modules.payments.order_service.OrderService.create_paid_report_order")
        self.create = c.start(); self.addCleanup(c.stop)
        self.create.return_value = SimpleNamespace(order_id=77, task_id=None)

    def test_requires_admin(self):
        self.assertEqual(self.client.post("/admin/api/test-report", json=BODY).status_code, 401)
        self.create.assert_not_called()

    def test_creates_zero_amount_order_and_dispatches(self):
        res = self.client.post("/admin/api/test-report", json=BODY, headers=KEY)
        self.assertEqual(res.status_code, 200, res.get_json())
        self.assertEqual(res.get_json()["order_id"], 77)
        payload = self.create.call_args.args[0]
        self.assertEqual(self.create.call_args.kwargs["amount_paise"], 0)
        self.assertEqual(payload["product"], "baby_janam_kundali_report")
        self.assertEqual(payload["language"], "hi")
        self.validate.assert_called_once()

    def test_unknown_or_inactive_product(self):
        self.query.get.return_value = None
        self.assertEqual(self.client.post("/admin/api/test-report", json=BODY, headers=KEY).status_code, 400)
        self.query.get.return_value = SimpleNamespace(active=False)
        self.assertEqual(self.client.post("/admin/api/test-report", json=BODY, headers=KEY).status_code, 400)
        self.create.assert_not_called()

    def test_validation_error_is_400(self):
        self.validate.side_effect = OrderValidationError("dob must be within 5 years")
        res = self.client.post("/admin/api/test-report", json=BODY, headers=KEY)
        self.assertEqual(res.status_code, 400)
        self.assertIn("5 years", res.get_json()["message"])
        self.create.assert_not_called()


if __name__ == "__main__":
    unittest.main()
