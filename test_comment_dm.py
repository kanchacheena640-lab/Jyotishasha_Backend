"""Comment-to-DM: matching, links, webhook, sending, token renewal, admin list.

Uses the local jyotishasha_local database only; Meta is always mocked. The three
comment_dm tables are emptied before each test.
"""
import hashlib
import hmac
import json
import os
import unittest
from datetime import timedelta
from types import SimpleNamespace
from unittest import mock
from urllib.parse import urlparse

DB_URL = os.environ.get("DATABASE_URL", "")
if urlparse(DB_URL).hostname not in ("127.0.0.1", "localhost") or urlparse(DB_URL).path != "/jyotishasha_local":
    raise SystemExit("REFUSING TO RUN: test_comment_dm.py needs the local jyotishasha_local database.")
os.environ["ADMIN_BRIDGE_SECRET"] = "test-bridge-secret-123456789012345"
os.environ.update({
    "COMMENT_DM_ENABLED": "true", "COMMENT_DM_VERIFY_TOKEN": "verify-me",
    "COMMENT_DM_IG_USER_ID": "IG1", "COMMENT_DM_IG_TOKEN": "ig-token", "COMMENT_DM_IG_APP_SECRET": "ig-secret",
    "COMMENT_DM_FB_PAGE_ID": "PAGE1", "COMMENT_DM_FB_TOKEN": "fb-token", "COMMENT_DM_FB_APP_SECRET": "fb-secret",
})

from flask import Flask

from extensions import db, jwt
from modules.comment_dm import meta_client, service
from modules.comment_dm.matching import build_message, find_rule, is_allowed_link, tracked_link
from modules.comment_dm.models import CommentDmEvent, CommentDmRule, CommentDmToken
from routes.routes_comment_dm import routes_comment_dm

KEY = {"X-Admin-Bridge-Key": os.environ["ADMIN_BRIDGE_SECRET"]}
HOOK, ADMIN = "/api/meta/comment-webhook", "/admin/api/comment-dm"
PAGE = "https://www.jyotishasha.com/hi/marriage-timing-by-date-of-birth"

app = Flask(__name__)
app.config.update(SQLALCHEMY_DATABASE_URI=DB_URL, JWT_SECRET_KEY="local-test-secret-key-0123456789abcdef")
db.init_app(app)
jwt.init_app(app)
app.register_blueprint(routes_comment_dm)


def rule(keywords, link=PAGE, message=None):
    return SimpleNamespace(keywords=keywords, link=link, message=message)


def ig(comment_id="c1", text="SHAADI", author="u1"):
    return {"object": "instagram", "entry": [{"id": "IG1", "changes": [{"field": "comments", "value": {
        "id": comment_id, "text": text, "from": {"id": author, "username": "x"}, "media": {"id": "m1"}}}]}]}


def fb(comment_id="p_c1", text="shaadi", author="u1", **over):
    value = {"item": "comment", "verb": "add", "comment_id": comment_id, "post_id": "p1", "message": text,
             "from": {"id": author}, **over}
    return {"object": "page", "entry": [{"id": "PAGE1", "changes": [{"field": "feed", "value": value}]}]}


def response(status=200, body=None):
    return mock.Mock(ok=status < 400, status_code=status, json=lambda: body or {})


class Matching(unittest.TestCase):
    def test_whole_word_any_case_and_hindi(self):
        r = rule("SHAADI, शादी")
        for text in ("shaadi", "Shaadi!!", "🙏SHAADI🙏", "mujhe shaadi batao", "शादी", "मेरी शादी?", "#shaadi"):
            self.assertIsNotNone(find_rule(text, [r]), text)
        for text in ("shaadish", "shaad", "शाद", "", "🙏"):
            self.assertIsNone(find_rule(text, [r]), text)

    def test_longest_keyword_wins(self):
        short, long = rule("yog"), rule("raj yog")
        self.assertEqual(find_rule("RAJ  YOG", [short, long]), (long, "raj yog"))

    def test_links(self):
        self.assertTrue(is_allowed_link(PAGE))
        for bad in ("http://www.jyotishasha.com/", "https://evil.com/", "https://www.jyotishasha.com@evil.com/",
                    "https://www.jyotishasha.com.evil.com/", "javascript:alert(1)", "https://www.jyotishasha.com/ x"):
            self.assertFalse(is_allowed_link(bad), bad)
        self.assertEqual(tracked_link(PAGE + "?a=1#top", "instagram", "raj yog"),
                         PAGE + "?a=1&utm_source=instagram&utm_medium=comment_dm&utm_campaign=raj_yog#top")
        self.assertIn("utm_campaign=mine", tracked_link(PAGE + "?utm_campaign=mine", "facebook", "x"))
        self.assertIn("utm_campaign=shaadi", build_message(rule("SHAADI, शादी"), "facebook"))


class WithDatabase(unittest.TestCase):
    def setUp(self):
        self.ctx = app.app_context()
        self.ctx.push()
        for model in (CommentDmEvent, CommentDmRule, CommentDmToken):
            model.query.delete()
        db.session.commit()
        self.client = app.test_client()
        patcher = mock.patch.object(service, "process_in_background")
        self.background = patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.ctx.pop)
        self.addCleanup(db.session.remove)

    def add(self, keywords="SHAADI", link=PAGE, **extra):
        return self.client.post(ADMIN, json={"keywords": keywords, "link": link, **extra}, headers=KEY)

    def hook(self, payload, secret="ig-secret"):
        raw = json.dumps(payload, ensure_ascii=False).encode()
        signature = "sha256=" + hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
        return self.client.post(HOOK, data=raw, headers={"X-Hub-Signature-256": signature},
                                content_type="application/json")

    def events(self):
        db.session.expire_all()
        return CommentDmEvent.query.order_by(CommentDmEvent.id).all()

    def test_webhook_check(self):
        url = HOOK + "?hub.mode=subscribe&hub.challenge=777&hub.verify_token="
        self.assertEqual(self.client.get(url + "verify-me").data, b"777")
        self.assertEqual(self.client.get(url + "wrong").status_code, 403)
        self.assertEqual(self.client.get(HOOK).status_code, 403)

    def test_unsigned_is_refused(self):
        self.add()
        self.assertEqual(self.hook(ig(), secret="wrong").status_code, 403)
        self.assertEqual(self.client.post(HOOK, json=ig()).status_code, 403)
        self.assertEqual(self.events(), [])

    def test_comment_is_saved_once_and_sent_once(self):
        self.add()
        for _ in range(3):
            self.assertEqual(self.hook(ig()).status_code, 200)
        self.assertEqual(len(self.events()), 1)
        with mock.patch.object(meta_client.requests, "post", return_value=response()) as post:
            self.assertEqual(service.send_waiting(), 1)
            self.assertEqual(service.send_waiting(), 0)
        post.assert_called_once()
        self.assertEqual(post.call_args.args[0], "https://graph.instagram.com/v25.0/IG1/messages")
        body = post.call_args.kwargs["json"]
        self.assertEqual(body["recipient"], {"comment_id": "c1"})
        self.assertIn(PAGE + "?utm_source=instagram&utm_medium=comment_dm&utm_campaign=shaadi", body["message"]["text"])
        self.assertEqual(self.events()[0].status, "sent")

    def test_facebook(self):
        self.add()
        self.hook(fb(), secret="fb-secret")
        for skip in (fb("p_c2", verb="edited"), fb("p_c3", item="reaction"), fb("p_c4", author="PAGE1")):
            self.hook(skip, secret="fb-secret")
        self.assertEqual([e.comment_id for e in self.events()], ["p_c1"])
        with mock.patch.object(meta_client.requests, "post", return_value=response()) as post:
            service.send_waiting()
        self.assertEqual(post.call_args.args[0], "https://graph.facebook.com/v25.0/PAGE1/messages")

    def test_ignored_comments(self):
        self.add()
        self.add("OFF", active=False)
        for payload in (ig(author="IG1"), ig(text="nice video"), ig(text="off"), {"object": "instagram"}, {}):
            self.assertEqual(self.hook(payload).status_code, 200)
        with mock.patch.dict(os.environ, {"COMMENT_DM_ENABLED": "false"}):
            self.hook(ig())
        self.assertEqual(self.events(), [])

    def test_temporary_error_retries_and_permanent_does_not(self):
        self.add()
        self.hook(ig("a"))
        with mock.patch.object(meta_client.requests, "post", return_value=response(500)):
            service.send_waiting()
        event = self.events()[0]
        self.assertEqual((event.status, event.attempts), ("pending", 1))
        event.updated_at -= timedelta(minutes=2)
        db.session.commit()
        refused = response(400, {"error": {"code": 10, "message": "no permission"}})
        with mock.patch.object(meta_client.requests, "post", return_value=refused):
            service.send_waiting()
        event = self.events()[0]
        self.assertEqual(event.status, "failed")
        self.assertIn("no permission", event.error)

    def test_token_is_renewed_encrypted_and_replaced_by_a_new_env_token(self):
        with mock.patch.object(meta_client.requests, "get", return_value=response(200, {"access_token": "new-one"})) as get:
            meta_client.refresh_instagram_token()
            meta_client.refresh_instagram_token()
        get.assert_called_once()
        self.assertNotIn("new-one", CommentDmToken.query.one().token_encrypted)
        self.assertEqual(meta_client._current_token("instagram")[0], "new-one")
        with mock.patch.dict(os.environ, {"COMMENT_DM_IG_TOKEN": "pasted-again"}):
            self.assertEqual(meta_client._current_token("instagram")[0], "pasted-again")

    def test_connect(self):
        self.assertIn(self.client.post(ADMIN + "/connect").status_code, (401, 403))
        answers = [response(), response(400, {"error": {"code": 190, "message": "expired"}})]
        with mock.patch.object(meta_client.requests, "post", side_effect=answers) as post:
            data = self.client.post(ADMIN + "/connect", headers=KEY).get_json()
        self.assertEqual(data["instagram"], "ok")
        self.assertIn("expired", data["facebook"])
        self.assertEqual([c.args[0].rsplit("/", 1)[1] for c in post.call_args_list], ["subscribed_apps"] * 2)
        self.assertEqual([c.kwargs["json"]["subscribed_fields"] for c in post.call_args_list], ["comments", "feed"])

    def test_admin(self):
        self.assertIn(self.client.get(ADMIN).status_code, (401, 403))
        self.assertEqual(self.add().status_code, 201)
        self.assertEqual(self.add("shaadi, vivah").status_code, 400)
        self.assertEqual(self.add("X", link="https://evil.com").status_code, 400)
        self.assertEqual(self.add("X", message="no link").status_code, 400)
        self.assertEqual(self.add("X", message="{link}" + "क" * 400).status_code, 400)
        self.assertEqual(self.add(" , ").status_code, 400)
        data = self.client.get(ADMIN, headers=KEY).get_json()
        self.assertEqual([r["keywords"] for r in data["rules"]], ["shaadi"])
        self.assertTrue(data["enabled"] and data["instagram_ready"] and data["facebook_ready"])
        url = f"{ADMIN}/{data['rules'][0]['id']}"
        body = {"keywords": "shaadi, शादी", "link": PAGE, "active": False}
        self.assertEqual(self.client.put(url, json=body, headers=KEY).status_code, 200)
        self.assertEqual(self.client.delete(url, headers=KEY).status_code, 200)
        self.assertEqual(self.client.delete(url, headers=KEY).status_code, 404)


if __name__ == "__main__":
    unittest.main()
