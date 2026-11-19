"""Fork-only error reporting to the self-hosted Bugsink (Sentry protocol).

PII is scrubbed client-side in before_send; init is a no-op without a DSN.
"""

import subprocess

SENSITIVE_HEADERS = {
    "cookie",
    "authorization",
    "x-webhook-signature",
    "x-forwarded-for",
    "x-real-ip",
}
SENSITIVE_REQUEST_KEYS = ("data", "cookies", "query_string", "env")


def before_send(event, hint):
    request = event.get("request")
    if request:
        for key in SENSITIVE_REQUEST_KEYS:
            request.pop(key, None)
        headers = request.get("headers")
        if isinstance(headers, dict):
            request["headers"] = {
                k: v for k, v in headers.items() if k.lower() not in SENSITIVE_HEADERS
            }
    if "user" in event:
        user = event["user"] or {}
        event["user"] = {"id": user["id"]} if "id" in user else {}
    for value in (event.get("exception") or {}).get("values") or []:
        for frame in (value.get("stacktrace") or {}).get("frames") or []:
            frame.pop("vars", None)
    return event


def git_release():
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            stderr=subprocess.DEVNULL,
            timeout=5,
            text=True,
        ).strip()
    except Exception:
        return None


def init_error_reporting(dsn, release=None):
    if not dsn:
        return False
    import sentry_sdk

    sentry_sdk.init(
        dsn=dsn,
        send_default_pii=False,
        max_request_body_size="never",
        include_local_variables=False,
        traces_sample_rate=0,
        before_send=before_send,
        environment="production",
        release=release,
    )
    return True
