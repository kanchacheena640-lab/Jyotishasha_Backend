"""Ask Now idempotent questions: a retry with the same request_id replays
the stored answer and never charges the free question / pack token twice.

Runs on an in-memory SQLite app with the Ask Now blueprint only; quota,
pack and generation are stubbed, so no Postgres, FCM or OpenAI is needed.
"""
import os
import sys
import types
import unittest
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# routes_chat imports admin_required from the notifications package, whose
# import needs FCM credentials. The admin-only debug route is not under test.
_stub = types.ModuleType("notifications.notification_routes")
_stub.admin_required = lambda f: f
sys.modules.setdefault("notifications.notification_routes", _stub)

from flask import Flask  # noqa: E402
from flask_jwt_extended import JWTManager, create_access_token  # noqa: E402

from extensions import db  # noqa: E402
from modules.models_asknow_request import AskNowRequest  # noqa: E402
import modules.services.asknow_request_service as svc  # noqa: E402
import routes.routes_chat as routes_chat  # noqa: E402

BIRTH = {"name": "T", "dob": "1990-01-01", "tob": "10:00", "lat": 28.6, "lng": 77.2}


def _make_app():
    app = Flask(__name__)
    app.config.update(
        SQLALCHEMY_DATABASE_URI="sqlite://",
        JWT_SECRET_KEY="test-secret-key-for-asknow-idempotency-0123",
        TESTING=True,
    )
    db.init_app(app)
    JWTManager(app)
    app.register_blueprint(routes_chat.routes_chat)
    with app.app_context():
        AskNowRequest.__table__.create(db.engine)
    return app


class _Counters:
    def __init__(self, free=True, tokens=0):
        self.free = free
        self.tokens = tokens
        self.generated = 0
        self.fail_generation = False


class IdempotentAskNowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _make_app()

    def setUp(self):
        self.ctx = self.app.app_context()
        self.ctx.push()
        AskNowRequest.query.delete()
        db.session.commit()
        self.c = _Counters()
        self.client = self.app.test_client()
        self.headers = {
            "Authorization": f"Bearer {create_access_token(identity='7')}",
            "Content-Type": "application/json",
        }
        c = self.c
        self._orig = {
            name: getattr(routes_chat, name)
            for name in (
                "has_free_quota", "use_free_quota", "restore_free_quota",
                "deduct_question", "restore_question", "chat_engine",
                "record_intent_history", "_emit_asknow_event",
            )
        }

        def use_free_quota(uid):
            c.free = False
            return None, None

        def deduct_question(uid):
            if c.tokens <= 0:
                return {"success": False, "message": "No active pack"}
            c.tokens -= 1
            return {"success": True, "remaining": c.tokens, "pack_id": 1}

        def chat_engine(birth, question):
            if c.fail_generation:
                raise RuntimeError("boom")
            c.generated += 1
            return {"answer": f"answer #{c.generated}"}

        routes_chat.has_free_quota = lambda uid: c.free
        routes_chat.use_free_quota = use_free_quota
        routes_chat.restore_free_quota = lambda uid, prev: setattr(c, "free", True)
        routes_chat.deduct_question = deduct_question
        routes_chat.restore_question = lambda uid, pid: setattr(c, "tokens", c.tokens + 1)
        routes_chat.chat_engine = chat_engine
        routes_chat.record_intent_history = lambda **kw: None
        routes_chat._emit_asknow_event = lambda **kw: None

    def tearDown(self):
        for name, fn in self._orig.items():
            setattr(routes_chat, name, fn)
        db.session.remove()
        self.ctx.pop()

    def _ask(self, path, request_id=None):
        body = {"question": "Q?", "birth": BIRTH}
        if request_id is not None:
            body["request_id"] = request_id
        return self.client.post(path, json=body, headers=self.headers)

    def test_free_retry_replays_answer_without_second_charge(self):
        first = self._ask("/api/chat/free", "req-free-0001")
        self.assertEqual(first.status_code, 200)
        self.assertFalse(self.c.free)

        retry = self._ask("/api/chat/free", "req-free-0001")
        self.assertEqual(retry.status_code, 200)
        self.assertEqual(retry.get_json()["answer"], first.get_json()["answer"])
        self.assertTrue(retry.get_json()["replayed"])
        self.assertEqual(self.c.generated, 1)

    def test_pack_retry_charges_one_token(self):
        self.c.tokens = 3
        self._ask("/api/chat/pack", "req-pack-0001")
        retry = self._ask("/api/chat/pack", "req-pack-0001")
        self.assertEqual(retry.status_code, 200)
        self.assertEqual(self.c.tokens, 2)
        self.assertEqual(retry.get_json()["remaining"], 2)

    def test_new_request_id_is_a_new_question(self):
        self.c.tokens = 3
        self._ask("/api/chat/pack", "req-pack-0001")
        self._ask("/api/chat/pack", "req-pack-0002")
        self.assertEqual(self.c.tokens, 1)

    def test_without_request_id_behaves_as_before(self):
        self.c.tokens = 2
        self._ask("/api/chat/pack")
        self._ask("/api/chat/pack")
        self.assertEqual(self.c.tokens, 0)
        self.assertEqual(AskNowRequest.query.count(), 0)

    def test_retry_while_generating_gets_in_progress(self):
        db.session.add(AskNowRequest(
            user_id=7, request_id="req-busy-0001", source="free", status="pending",
        ))
        db.session.commit()
        res = self._ask("/api/chat/free", "req-busy-0001")
        self.assertEqual(res.status_code, 409)
        self.assertEqual(res.get_json()["error"], "in_progress")
        self.assertTrue(self.c.free)

    def test_failed_generation_releases_the_id(self):
        self.c.fail_generation = True
        res = self._ask("/api/chat/free", "req-fail-0001")
        self.assertEqual(res.status_code, 502)
        self.assertTrue(self.c.free)
        self.assertEqual(AskNowRequest.query.count(), 0)

        self.c.fail_generation = False
        again = self._ask("/api/chat/free", "req-fail-0001")
        self.assertEqual(again.status_code, 200)

    def test_no_quota_releases_the_id(self):
        res = self._ask("/api/chat/pack", "req-none-0001")
        self.assertEqual(res.status_code, 403)
        self.assertEqual(AskNowRequest.query.count(), 0)

    def test_stale_pending_claim_is_taken_over(self):
        old = datetime.utcnow() - svc.STALE_PENDING - timedelta(seconds=5)
        db.session.add(AskNowRequest(
            user_id=7, request_id="req-old-00001", source="free", status="pending",
            created_at=old, updated_at=old,
        ))
        db.session.commit()
        res = self._ask("/api/chat/free", "req-old-00001")
        self.assertEqual(res.status_code, 200)

    def test_status_advertises_idempotent_requests(self):
        orig = {}
        import modules.services.free_quota_service as fq
        import modules.services.chat_pack_service as cp
        orig["fq"], orig["cp"] = fq.get_free_quota_status, cp.get_pack_status
        fq.get_free_quota_status = lambda uid: {"used_today": False}
        cp.get_pack_status = lambda uid: {"remaining": 0}
        import routes.routes_chat as rc
        orig["ask"], rc.ask_status = rc.ask_status, lambda uid: {"free_available": True, "remaining": 0}
        try:
            res = self.client.get("/api/chat/status", headers=self.headers)
        finally:
            fq.get_free_quota_status, cp.get_pack_status = orig["fq"], orig["cp"]
            rc.ask_status = orig["ask"]
        self.assertTrue(res.get_json()["idempotent_requests"])
        # The app switches to /api/ask/* when this is here.
        self.assertEqual(res.get_json()["ask"], {"free_available": True, "remaining": 0})


class NormalizeRequestIdTest(unittest.TestCase):
    def test_accepts_plain_tokens_only(self):
        self.assertEqual(svc.normalize_request_id(" abc-123_XYZ "), "abc-123_XYZ")
        self.assertIsNone(svc.normalize_request_id("short"))
        self.assertIsNone(svc.normalize_request_id("x" * 65))
        self.assertIsNone(svc.normalize_request_id("has space 123"))
        self.assertIsNone(svc.normalize_request_id(12345678))
        self.assertIsNone(svc.normalize_request_id(None))


if __name__ == "__main__":
    unittest.main()
