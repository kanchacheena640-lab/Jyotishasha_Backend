"""Verify visible and silent FCM sends with a local DB and a mocked SDK."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from app import app
from extensions import db
from modules.models_user import AppUser
from modules.auth.models import User

from services.notification_engine import (
    FcmDeliveryBatch,
    send_data_only_notification,
    send_push_notification,
)


class SendPushNotificationInvalidTokenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.context = app.app_context(); cls.context.push()
        cls.base = 981900
        for offset in (0, 1):
            assert not User.query.filter_by(id=cls.base + offset).first()
            assert not AppUser.query.filter_by(id=cls.base + 100 + offset).first()
        db.session.add(User(id=cls.base, firebase_uid='n2b-fb-0', name='n2b-fb-0', email='n2b-fb-0@example.invalid'))
        db.session.add(User(id=cls.base + 1, firebase_uid='n2b-fb-1', name='n2b-fb-1', email='n2b-fb-1@example.invalid'))
        db.session.add(AppUser(id=cls.base + 100, firebase_uid='n2b-fb-0', fcm_token='token-user-a', lang='en'))
        db.session.add(AppUser(id=cls.base + 101, firebase_uid='n2b-fb-1', fcm_token='token-user-b', lang='en'))
        db.session.commit()

    @classmethod
    def tearDownClass(cls):
        AppUser.query.filter(AppUser.id.in_([cls.base + 100, cls.base + 101])).delete(synchronize_session=False)
        User.query.filter(User.id.in_([cls.base, cls.base + 1])).delete(synchronize_session=False)
        db.session.commit(); db.session.remove(); cls.context.pop()

    def setUp(self):
        # Reset both fixture users' tokens to their known-good starting
        # values before every test, regardless of what a previous test
        # in this class mutated them to.
        user_a = db.session.get(AppUser, self.base + 100)
        user_a.fcm_token = 'token-user-a'
        user_b = db.session.get(AppUser, self.base + 101)
        user_b.fcm_token = 'token-user-b'
        db.session.commit()

    # ------------------------------------------------------------
    # A: UnregisteredError -> return False, failed token cleared
    # ------------------------------------------------------------
    def test_a_unregistered_error_returns_false_and_clears_the_failed_token(self):
        from firebase_admin import messaging
        with patch('firebase_admin.messaging.send', side_effect=messaging.UnregisteredError('gone')) as mock_send:
            result = send_push_notification(
                token='token-user-a', title='t', body='b',
                app_user_id=self.base + 100,
            )
        self.assertEqual(mock_send.call_count, 1)
        self.assertFalse(result, "public bool contract must be preserved -- False on failure")

        user_a = db.session.get(AppUser, self.base + 100)
        db.session.refresh(user_a)
        self.assertIsNone(user_a.fcm_token, "a definitively-invalid token must be cleared")

    def test_a2_sender_id_mismatch_also_clears(self):
        from firebase_admin import messaging
        with patch('firebase_admin.messaging.send', side_effect=messaging.SenderIdMismatchError('wrong project')):
            result = send_push_notification(
                token='token-user-a', title='t', body='b',
                app_user_id=self.base + 100,
            )
        self.assertFalse(result)
        user_a = db.session.get(AppUser, self.base + 100)
        db.session.refresh(user_a)
        self.assertIsNone(user_a.fcm_token)

    # ------------------------------------------------------------
    # B: another user's token is untouched
    # ------------------------------------------------------------
    def test_b_another_users_token_is_never_touched(self):
        from firebase_admin import messaging
        with patch('firebase_admin.messaging.send', side_effect=messaging.UnregisteredError('gone')):
            send_push_notification(
                token='token-user-a', title='t', body='b',
                app_user_id=self.base + 100,
            )
        user_b = db.session.get(AppUser, self.base + 101)
        db.session.refresh(user_b)
        self.assertEqual(user_b.fcm_token, 'token-user-b',
                          "clearing user A's dead token must never affect user B's row")

    # ------------------------------------------------------------
    # C: token refreshed between the failed attempt and cleanup
    # ------------------------------------------------------------
    def test_c_token_refreshed_mid_attempt_is_never_cleared(self):
        from firebase_admin import messaging

        def flaky_then_refreshed(message):
            user_a = db.session.get(AppUser, self.base + 100)
            user_a.fcm_token = 'brand-new-refreshed-token'
            db.session.commit()
            raise messaging.UnregisteredError('gone')

        batch = FcmDeliveryBatch()
        with patch('firebase_admin.messaging.send', side_effect=flaky_then_refreshed) as mock_send:
            result = send_push_notification(
                token='token-user-a', title='t', body='b',
                app_user_id=self.base + 100, batch=batch,
            )
        self.assertFalse(result)
        self.assertEqual(mock_send.call_count, 1)
        self.assertEqual(batch.counts["cleanup_no_match"], 1)

        user_a = db.session.get(AppUser, self.base + 100)
        db.session.refresh(user_a)
        self.assertEqual(
            user_a.fcm_token, 'brand-new-refreshed-token',
            "an invalid-token result for a STALE token value must never clear the CURRENT one",
        )
        with patch('firebase_admin.messaging.send', return_value='accepted') as mock_send:
            self.assertTrue(send_push_notification(
                user_a.fcm_token, 't', 'b', app_user_id=user_a.id, batch=batch,
            ))
        self.assertEqual(mock_send.call_count, 1)

    # ------------------------------------------------------------
    # D: UnavailableError -> token untouched, retry count preserved
    # ------------------------------------------------------------
    def test_d_transient_error_never_clears_token_and_still_retries_twice(self):
        from firebase_admin import exceptions
        with patch('firebase_admin.messaging.send',
                   side_effect=exceptions.UnavailableError('down')) as mock_send:
            result = send_push_notification(
                token='token-user-a', title='t', body='b',
                app_user_id=self.base + 100,
            )
        self.assertFalse(result)
        self.assertEqual(mock_send.call_count, 2,
                          "the existing two-attempt retry structure must be completely unchanged")

        user_a = db.session.get(AppUser, self.base + 100)
        db.session.refresh(user_a)
        self.assertEqual(user_a.fcm_token, 'token-user-a',
                          "a transient/retryable error must never clear the token")

    def test_d2_unknown_error_never_clears_token(self):
        with patch('firebase_admin.messaging.send', side_effect=RuntimeError('socket exploded')):
            result = send_push_notification(
                token='token-user-a', title='t', body='b',
                app_user_id=self.base + 100,
            )
        self.assertFalse(result)
        user_a = db.session.get(AppUser, self.base + 100)
        db.session.refresh(user_a)
        self.assertEqual(user_a.fcm_token, 'token-user-a')

    # ------------------------------------------------------------
    # Backward-compatibility: app_user_id is optional
    # ------------------------------------------------------------
    def test_no_app_user_id_does_not_clear_or_retry_unregistered_token(self):
        from firebase_admin import messaging
        with patch('firebase_admin.messaging.send',
                   side_effect=messaging.UnregisteredError('gone')) as mock_send:
            result = send_push_notification(token='token-user-a', title='t', body='b')
        self.assertFalse(result)
        self.assertEqual(mock_send.call_count, 1)

        user_a = db.session.get(AppUser, self.base + 100)
        db.session.refresh(user_a)
        self.assertEqual(user_a.fcm_token, 'token-user-a',
                          "omitting app_user_id must never guess/clear by token alone")

    def test_dismissal_cleans_token_and_batch_skips_it_across_payloads(self):
        from firebase_admin import messaging

        batch = FcmDeliveryBatch()
        with patch('firebase_admin.messaging.send', side_effect=messaging.UnregisteredError('gone')) as mock_send:
            self.assertFalse(send_data_only_notification(
                'token-user-a', {'action': 'dismiss_panchang'},
                app_user_id=self.base + 100, batch=batch,
            ))
            self.assertFalse(send_push_notification(
                'token-user-a', 't', 'b', app_user_id=self.base + 100, batch=batch,
            ))
        self.assertEqual(mock_send.call_count, 1)
        self.assertEqual(batch.counts["invalid_token"], 1)
        self.assertEqual(batch.counts["cleanup_cleared"], 1)
        self.assertEqual(batch.counts["skipped_invalid"], 1)
        user = db.session.get(AppUser, self.base + 100)
        db.session.refresh(user)
        self.assertIsNone(user.fcm_token)

    def test_dismissal_success_preserves_silent_payload(self):
        batch = FcmDeliveryBatch()
        data = {'action': 'dismiss_panchang', 'tag': 'panchang_morning'}
        with patch('firebase_admin.messaging.send', return_value='accepted') as mock_send:
            self.assertTrue(send_data_only_notification('token-user-a', data, batch=batch))
        message = mock_send.call_args.args[0]
        self.assertIsNone(message.notification)
        self.assertEqual(message.data, data)
        self.assertEqual(batch.counts["accepted"], 1)
        with patch('builtins.print') as log:
            batch.log_summary('dismiss_panchang')
        self.assertIn('accepted=1', log.call_args.args[0])
        self.assertNotIn('token-user-a', log.call_args.args[0])

    def test_dismissal_job_cleans_bad_token_and_sends_to_valid_recipient(self):
        from firebase_admin import messaging
        from services.event_scheduler import run_panchang_dismiss_job

        recipient_ids = [self.base + 100, self.base + 101]
        attempts = []

        def send(message):
            attempts.append(message.token)
            if message.token == 'token-user-a':
                raise messaging.UnregisteredError('gone')
            return 'accepted'

        with (
            patch('services.event_scheduler.create_app', return_value=app),
            patch('services.event_scheduler.AstroEvent') as event,
            patch('services.event_scheduler.NotificationLog') as log,
            patch('firebase_admin.messaging.send', side_effect=send),
            patch('builtins.print') as output,
        ):
            event.query.filter_by.return_value.first.return_value = SimpleNamespace(id=1)
            log.query.filter_by.return_value.all.return_value = [
                SimpleNamespace(user_id=user_id) for user_id in recipient_ids
            ]
            run_panchang_dismiss_job()

        self.assertCountEqual(attempts, ['token-user-a', 'token-user-b'])
        self.assertIsNone(db.session.get(AppUser, recipient_ids[0]).fcm_token)
        self.assertEqual(db.session.get(AppUser, recipient_ids[1]).fcm_token, 'token-user-b')
        summary = next(
            call.args[0] for call in output.call_args_list
            if call.args[0].startswith('FCM delivery summary')
        )
        self.assertIn('accepted=1', summary)
        self.assertIn('cleanup_cleared=1', summary)
        self.assertNotIn('token-user', summary)

    def test_failed_cleanup_still_suppresses_token_for_batch(self):
        from firebase_admin import messaging

        batch = FcmDeliveryBatch()
        with (
            patch('firebase_admin.messaging.send', side_effect=messaging.UnregisteredError('gone')) as mock_send,
            patch('notifications.firebase_transport.clear_invalid_fcm_token', side_effect=RuntimeError),
        ):
            for _ in range(2):
                self.assertFalse(send_data_only_notification(
                    'token-user-a', app_user_id=self.base + 100, batch=batch,
                ))
        self.assertEqual(mock_send.call_count, 1)
        self.assertEqual(batch.counts["cleanup_error"], 1)
        self.assertEqual(batch.counts["skipped_invalid"], 1)

    def test_cleanup_does_not_commit_callers_pending_changes(self):
        from firebase_admin import messaging

        user_b = db.session.get(AppUser, self.base + 101)
        user_b.lang = 'hi'
        with patch('firebase_admin.messaging.send', side_effect=messaging.UnregisteredError('gone')):
            self.assertFalse(send_push_notification(
                'token-user-a', 't', 'b', app_user_id=self.base + 100,
            ))
        db.session.rollback()
        self.assertEqual(user_b.lang, 'en')
        self.assertIsNone(db.session.get(AppUser, self.base + 100).fcm_token)

    def test_successful_send_returns_true_unchanged(self):
        with patch('firebase_admin.messaging.send', return_value='projects/x/messages/1') as mock_send:
            result = send_push_notification(
                token='token-user-a', title='t', body='b', data={'count': 2},
                android_tag='panchang_morning', app_user_id=self.base + 100,
            )
        self.assertTrue(result)
        message = mock_send.call_args.args[0]
        self.assertEqual((message.notification.title, message.notification.body), ('t', 'b'))
        self.assertEqual(message.data, {'count': '2'})
        self.assertEqual(message.android.notification.tag, 'panchang_morning')
        user_a = db.session.get(AppUser, self.base + 100)
        db.session.refresh(user_a)
        self.assertEqual(user_a.fcm_token, 'token-user-a')


if __name__ == '__main__':
    unittest.main()
