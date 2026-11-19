"""
Pin the existing bot friction on anonymous request creation.

The logged-in request throttle is already pinned by test_throttling and
test_default_request_throttle_blocks_excess_requests in test_request.py.
"""

import copy
from datetime import datetime, timezone
from unittest import mock

from django.core import mail
from django.core.cache import cache
from django.urls import reverse

import pytest

from froide.account.models import User
from froide.foirequest.models import FoiRequest
from froide.publicbody.models import PublicBody

CLIENT_IP = "203.0.113.7"


@pytest.fixture
def spam_on(settings):
    settings.FROIDE_CONFIG = copy.deepcopy(settings.FROIDE_CONFIG)
    settings.FROIDE_CONFIG["spam_protection"] = True
    settings.FROIDE_CONFIG["target_countries"] = None
    settings.FROIDE_CONFIG["suspicious_asn_provider_list"] = None
    cache.clear()
    with mock.patch("froide.helper.spam.get_tor_exit_ips", return_value=set()):
        yield
    cache.clear()


@pytest.fixture
def pb(world):
    return PublicBody.objects.filter(jurisdiction__slug="nrw")[0]


def _post(
    client, pb, email="bot@example.com", age=60, ip=CLIENT_IP, headers=None, **extra
):
    data = {
        "subject": "Spam protection test",
        "body": "This is a test body",
        "first_name": "Some",
        "last_name": "Body",
        "address": "TestStreet 3\n55555 Town",
        "user_email": email,
        "terms": "on",
        "public": False,
        "private": True,
        "publicbody": pb.pk,
        "time": datetime.now(timezone.utc).timestamp() - age,
    }
    data.update(extra)
    return client.post(
        reverse("foirequest-make_request"), data, REMOTE_ADDR=ip, **(headers or {})
    )


@pytest.mark.django_db
def test_honeypot_blocks_request(world, client, pb, spam_on):
    client.logout()
    response = _post(client, pb, phone="555-1234")
    assert response.status_code == 400
    assert "phone" in response.context["user_form"].errors
    assert not FoiRequest.objects.filter(title="Spam protection test").exists()
    assert not User.objects.filter(email="bot@example.com").exists()
    assert len(mail.outbox) == 0


@pytest.mark.django_db
def test_too_fast_submission_blocked(world, client, pb, spam_on):
    client.logout()
    response = _post(client, pb, age=1)
    assert response.status_code == 400
    assert "time" in response.context["user_form"].errors
    assert not FoiRequest.objects.filter(title="Spam protection test").exists()
    assert len(mail.outbox) == 0


@pytest.mark.django_db
def test_valid_anonymous_request_awaits_confirmation(world, client, pb, spam_on):
    client.logout()
    response = _post(client, pb)
    assert response.status_code == 302
    user = User.objects.get(email="bot@example.com")
    assert not user.is_active
    req = FoiRequest.objects.get(user=user)
    assert req.status == FoiRequest.STATUS.AWAITING_USER_CONFIRMATION
    assert req.visibility == FoiRequest.VISIBILITY.INVISIBLE
    message = req.foimessage_set.get()
    assert message.sent is False
    # Only the confirmation mail to the user; nothing to the public body.
    assert len(mail.outbox) == 1
    assert mail.outbox[0].to == ["bot@example.com"]
    assert pb.email not in mail.outbox[0].to


@pytest.mark.django_db
def test_signup_action_limit_blocks_same_ip(world, client, pb, spam_on):
    client.logout()
    # action_limit is 5: too_many_actions blocks once the counter exceeds it.
    results = []
    for i in range(8):
        response = _post(client, pb, email="bot%d@example.com" % i)
        results.append(response.status_code)
        if response.status_code == 400:
            assert "Too many actions" in str(response.context["user_form"].errors)
            break
    assert results[:6] == [302] * 6
    assert results[6] == 400
    emails = ["bot%d@example.com" % i for i in range(8)]
    assert User.objects.filter(email__in=emails).count() == 6


@pytest.mark.django_db
def test_signup_action_limit_is_per_ip(world, client, pb, spam_on):
    client.logout()
    for i in range(7):
        _post(client, pb, email="bot%d@example.com" % i)
    response = _post(client, pb, email="other@example.com", ip="203.0.113.99")
    assert response.status_code == 302


@pytest.mark.django_db
def test_xff_last_entry_is_used_for_ip_keying(world, client, pb, spam_on):
    """get_client_ip keys on the LAST X-Forwarded-For entry (the proxy-appended one)."""
    client.logout()
    for i in range(7):
        _post(
            client,
            pb,
            email="bot%d@example.com" % i,
            ip="10.0.0.1",
            headers={"HTTP_X_FORWARDED_FOR": "198.51.100.%d, %s" % (i, CLIENT_IP)},
        )
    # Same trailing IP, different spoofed leading entry -> still blocked.
    response = _post(
        client,
        pb,
        email="late@example.com",
        ip="10.0.0.1",
        headers={"HTTP_X_FORWARDED_FOR": "198.51.100.200, %s" % CLIENT_IP},
    )
    assert response.status_code == 400
