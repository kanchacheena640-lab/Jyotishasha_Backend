import smtplib
import unittest
from datetime import datetime, timedelta
from types import SimpleNamespace

from modules.payments.auto_report_recovery import decide
from modules.payments.report_delivery_service import _safe_delivery_failure


class TestPaidReportRecoveryPolicy(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 15, 8)
        self.order = SimpleNamespace(
            status="PAID", payment_status="PAID", report_stage="Ready",
            email_status="NOT_ATTEMPTED", processing_started_at=None,
            paid_at=self.now - timedelta(hours=2), email_last_attempt_at=None,
            email_error=None,
        )

    def test_ready_unsent_is_retryable_but_relay_accepted_is_not(self):
        self.assertEqual(decide(self.order, self.now), ("delivery", "RETRY_DELIVERY"))
        self.order.email_status = "SENT"
        self.assertIsNone(decide(self.order, self.now))

    def test_stale_sending_alerts_without_resend(self):
        self.order.email_status = "SENDING"
        self.assertEqual(decide(self.order, self.now), ("delivery", "SMTP_ACCEPTANCE_UNKNOWN"))
        self.order.email_last_attempt_at = self.now
        self.assertIsNone(decide(self.order, self.now))

    def test_queued_and_processing_both_alert_when_stale(self):
        for state in ("Queued", "Processing"):
            self.order.report_stage = state
            self.assertEqual(decide(self.order, self.now), ("generation", "GENERATION_STALLED"))
        self.order.processing_started_at = self.now
        self.assertIsNone(decide(self.order, self.now))

    def test_payment_mismatch_does_not_dispatch(self):
        self.order.payment_status = "PENDING"
        self.assertEqual(decide(self.order, self.now), ("payment", "PAYMENT_STATE_MISMATCH"))

    def test_safe_retry_distinguishes_rejection_and_unknown_acceptance(self):
        self.assertEqual(_safe_delivery_failure(smtplib.SMTPDataError(451, b"later")),
                         ("FAILED", "SMTP_TEMPORARY_REJECTION"))
        self.assertEqual(_safe_delivery_failure(smtplib.SMTPRecipientsRefused({"redacted": (550, b"no")})),
                         ("FAILED", "SMTP_RECIPIENT_REJECTED"))
        self.assertEqual(_safe_delivery_failure(TimeoutError()),
                         ("SENDING", "SMTP_ACCEPTANCE_UNKNOWN"))
        self.assertEqual(_safe_delivery_failure(FileNotFoundError()),
                         ("FAILED", "ARTIFACT_UNAVAILABLE"))


if __name__ == "__main__":
    unittest.main()
