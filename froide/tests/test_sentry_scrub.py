from unittest import mock

from django.test import SimpleTestCase

from froide import error_reporting


def make_event():
    return {
        "request": {
            "url": "https://foi.publicinformation.ie/account/login/",
            "method": "POST",
            "data": {"password": "hunter2"},
            "cookies": {"sessionid": "abc"},
            "query_string": "token=secret",
            "env": {"REMOTE_ADDR": "1.2.3.4"},
            "headers": {
                "Cookie": "sessionid=abc",
                "authorization": "Bearer x",
                "X-Webhook-Signature": "sig",
                "X-FORWARDED-FOR": "1.2.3.4",
                "x-real-ip": "1.2.3.4",
                "User-Agent": "curl/8",
            },
        },
        "user": {
            "id": "42",
            "email": "a@b.ie",
            "username": "ab",
            "ip_address": "1.2.3.4",
        },
        "exception": {
            "values": [
                {
                    "stacktrace": {
                        "frames": [
                            {"function": "f", "vars": {"password": "x"}},
                            {"function": "g"},
                        ]
                    }
                }
            ]
        },
    }


class BeforeSendTest(SimpleTestCase):
    def test_scrubs_request(self):
        event = error_reporting.before_send(make_event(), {})
        req = event["request"]
        for key in ("data", "cookies", "query_string", "env"):
            self.assertNotIn(key, req)
        self.assertEqual(req["headers"], {"User-Agent": "curl/8"})
        self.assertEqual(req["url"], "https://foi.publicinformation.ie/account/login/")

    def test_user_reduced_to_id(self):
        event = error_reporting.before_send(make_event(), {})
        self.assertEqual(event["user"], {"id": "42"})

    def test_user_without_id(self):
        event = make_event()
        event["user"] = {"email": "a@b.ie"}
        self.assertEqual(error_reporting.before_send(event, {})["user"], {})

    def test_frame_vars_removed(self):
        event = error_reporting.before_send(make_event(), {})
        for frame in event["exception"]["values"][0]["stacktrace"]["frames"]:
            self.assertNotIn("vars", frame)

    def test_minimal_event(self):
        self.assertEqual(error_reporting.before_send({}, {}), {})


class InitTest(SimpleTestCase):
    @mock.patch("sentry_sdk.init")
    def test_skipped_with_empty_dsn(self, init):
        self.assertFalse(error_reporting.init_error_reporting(""))
        init.assert_not_called()

    @mock.patch("sentry_sdk.init")
    def test_options(self, init):
        self.assertTrue(
            error_reporting.init_error_reporting("https://k@h.example/1", release="abc")
        )
        kw = init.call_args.kwargs
        self.assertEqual(kw["dsn"], "https://k@h.example/1")
        self.assertIs(kw["send_default_pii"], False)
        self.assertEqual(kw["max_request_body_size"], "never")
        self.assertIs(kw["include_local_variables"], False)
        self.assertEqual(kw["traces_sample_rate"], 0)
        self.assertIs(kw["before_send"], error_reporting.before_send)
        self.assertEqual(kw["environment"], "production")
        self.assertEqual(kw["release"], "abc")
