import base64
import time
from urllib.parse import quote

import pytest

from froide.foirequest.tests.factories import FoiRequestFactory
from froide.foirequest.utils import (
    apply_minimum_redaction,
    redact_encoded_secret_urls,
    redact_plaintext_with_request,
)

CODE = "abcdef0123456789abcdef0123456789abcdef01"
SECRET_URL = f"https://foi.example.org/request/16/upload/{CODE}/"
AUTH_URL = f"https://foi.example.org/r/16/auth/{CODE}/"


def b64(url):
    return base64.b64encode(url.encode()).decode()


def b64_urlsafe(url):
    return base64.urlsafe_b64encode(url.encode()).decode().rstrip("=")


def proofpoint_v2(url):
    return url.replace("/", "_").replace(":", "-3A")


WRAPPED = {
    "base64": f"https://scan.example/ux/{b64(SECRET_URL)}/FDD632FC?c=5&docs=1",
    "base64-urlsafe": f"https://scan.example/?u={b64_urlsafe(SECRET_URL)}",
    "base64-auth": f"https://scan.example/ux/{b64(AUTH_URL)}/FDD632FC",
    "percent": f"https://safelinks.example/?url={quote(SECRET_URL, safe='')}&data=05",
    "percent-twice": "https://safelinks.example/?url="
    + quote(quote(SECRET_URL, safe=""), safe=""),
    "proofpoint-v2": "https://urldefense.example/v2/url?u="
    + proofpoint_v2(SECRET_URL)
    + "&d=DwMF",
    "base64-in-percent": "https://a.example/?url="
    + quote(f"https://scan.example/ux/{b64(SECRET_URL)}/F", safe=""),
}


@pytest.mark.parametrize("url", WRAPPED.values(), ids=WRAPPED.keys())
def test_encoded_secret_url_is_replaced(url, settings):
    settings.SITE_URL = "https://foi.example.org"

    text = redact_encoded_secret_urls(f"Upload here:\n<{url}>\nThanks")

    assert text == "Upload here:\n<https://foi.example.org/r/16/>\nThanks"


def test_encoded_secret_address_is_replaced(settings):
    settings.FOI_EMAIL_DOMAIN = "in.example.org"
    url = "https://safelinks.example/?url=https%3A%2F%2Fa.example&data=a.b2c%40in.example.org"

    text = redact_encoded_secret_urls(f"See {url} now")

    assert "a.b2c" not in text
    assert text.startswith("See ") and text.endswith(" now")


@pytest.mark.parametrize(
    "url",
    [
        "https://www.tii.ie/en/compliance/?q=a%20b",
        "https://safelinks.example/?url=https%3A%2F%2Fwww.tii.ie%2F",
        f"https://scan.example/ux/{b64('https://www.tii.ie/')}/F",
        "https://example.org/aHR0c",
        "https://example.org/%ZZ-3A__",
    ],
)
def test_other_urls_are_unchanged(url):
    assert redact_encoded_secret_urls(f"See {url} now") == f"See {url} now"


def test_long_input_is_fast():
    text = "https://example.org/" + "aHR0c" * 20000 + "%25" * 20000

    start = time.monotonic()
    redact_encoded_secret_urls(text)

    assert time.monotonic() - start < 2


@pytest.mark.django_db
def test_message_redaction_covers_encoded_urls():
    foirequest = FoiRequestFactory()
    text = f"Upload: {WRAPPED['base64']}"

    for redacted in (
        redact_plaintext_with_request(text, foirequest),
        apply_minimum_redaction(foirequest, text),
    ):
        assert "aHR0c" not in redacted
        assert "/r/16/" in redacted
