import json
import os

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")


def _load(name):
    with open(os.path.join(FIXTURES, name)) as f:
        return json.load(f)


SIGNING_SECRET = "test-signing-secret-xyz"


def sign(body, secret=SIGNING_SECRET):
    import hashlib
    import hmac

    if isinstance(body, str):
        body = body.encode()
    return hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def post_signed(client, url, payload, secret=SIGNING_SECRET):
    body = json.dumps(payload)
    return client.post(
        url,
        data=body,
        content_type="application/json",
        headers={"X-Webhook-Signature": sign(body, secret)},
    )
