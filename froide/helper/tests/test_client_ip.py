from django.test import RequestFactory

from froide.helper.utils import get_client_ip


def test_get_client_ip_single_entry_xff():
    # Caddy overwrites X-Forwarded-For with the real visitor IP, so Django
    # must see exactly one entry; the last (only) entry is the visitor.
    request = RequestFactory().get("/", HTTP_X_FORWARDED_FOR="203.0.113.7")
    assert get_client_ip(request) == "203.0.113.7"


def test_get_client_ip_falls_back_to_remote_addr():
    request = RequestFactory().get("/", REMOTE_ADDR="198.51.100.9")
    assert get_client_ip(request) == "198.51.100.9"
