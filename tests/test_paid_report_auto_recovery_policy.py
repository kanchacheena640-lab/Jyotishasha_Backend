import smtplib
import unittest
from unittest.mock import patch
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

 
class TestMalformedHoroscopeRecovery(unittest.TestCase):
    def test_b_retries_once_without_repeating_valid_a(self):
        from modules.payments import horoscope_2027_narrative as report

        def completion(raw):
            return report.ReportAICompletion(
                content=raw, model="mock", input_tokens=1, output_tokens=2,
                total_tokens=3, duration_seconds=1,
            )

        sequence = iter([completion("A"), completion("invalid"), completion("B")])
        calls = []

        def generate(prompt):
            calls.append(prompt)
            return next(sequence)

        def validate(part, raw, evidence, language):
            if raw == "invalid":
                raise report.ReportMetadataError("Extra data")
            return {part: raw}

        with patch.object(report, "validate_part", side_effect=validate), patch.dict(report.MIN_TOTAL_WORDS, {"en": 0}):
            sections, total = report.generate_horoscope_2027_sections(("A", "B"), {}, "en", generate)
        self.assertEqual(sections, {"A": "A", "B": "B"})
        self.assertEqual(len(calls), 3)
        self.assertEqual(calls[:2], ["A", "B"])
        self.assertTrue(calls[2].startswith("B"))
        self.assertEqual(total.total_tokens, 9)


if __name__ == "__main__":
    unittest.main()
