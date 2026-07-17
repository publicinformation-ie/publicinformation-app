import json
from datetime import timedelta

from django.db.models import signals
from django.test import Client, override_settings
from django.urls import reverse
from django.utils import timezone

import pytest
from factory.django import mute_signals

from froide.foirequest.models import DeferredMessage, FoiMessage
from froide.foirequest.tests import factories

from .conftest import _load


@pytest.fixture
def foirequest(world):
    with mute_signals(signals.pre_save, signals.post_save):
        # Matches the sender address in the reply_with_attachment.json fixture
        # so Froide's own check_delivery_conditions() can match the reply to
        # this request's public body (per the "test bodies use
        # dave+testbodyN@..." convention in docs/DEV_SETUP.md).
        public_body = factories.PublicBodyFactory.create(
            email="dave+testbody1@gingertechie.com"
        )
        req = factories.FoiRequestFactory.create(
            site=world,
            public_body=public_body,
            secret_address="request-42@in.publicinformation.ie",
            created_at=timezone.now() - timedelta(days=1),
            last_message=timezone.now() - timedelta(days=1),
        )
        factories.FoiMessageFactory.create(
            request=req, timestamp=timezone.now() - timedelta(days=1)
        )
    return req


@pytest.mark.django_db(transaction=True)
@override_settings(
    EMAILCONNECT_WEBHOOK_TOKEN="test-token-abc123",
    CELERY_TASK_ALWAYS_EAGER=True,
    FOI_EMAIL_DOMAIN="in.publicinformation.ie",
)
def test_reply_with_attachment_is_threaded_and_stored(foirequest):
    client = Client()
    url = reverse("emailconnect-webhook")
    payload = _load("reply_with_attachment.json")

    response = client.post(
        url,
        data=json.dumps(payload),
        content_type="application/json",
        headers={"Authorization": "Bearer test-token-abc123"},
    )
    assert response.status_code == 200

    foirequest.refresh_from_db()
    messages = list(FoiMessage.objects.filter(request=foirequest).order_by("timestamp"))
    # index 0 is the factory-created initial request message; index 1 is our reply
    assert len(messages) == 2
    reply = messages[1]
    assert reply.subject == "Re: FOI request - decision attached"
    assert len(reply.attachments) == 1
    assert reply.attachments[0].name == "decision.pdf"
    with reply.attachments[0].file.open("rb") as f:
        assert f.read() == b"%PDF-1.4 test"


@pytest.mark.django_db(transaction=True)
@override_settings(
    EMAILCONNECT_WEBHOOK_TOKEN="test-token-abc123",
    CELERY_TASK_ALWAYS_EAGER=True,
    FOI_EMAIL_DOMAIN="in.publicinformation.ie",
)
def test_out_of_office_reply_is_tagged_and_hidden(foirequest):
    client = Client()
    url = reverse("emailconnect-webhook")
    payload = _load("reply_autoreply_subject.json")

    response = client.post(
        url,
        data=json.dumps(payload),
        content_type="application/json",
        headers={"Authorization": "Bearer test-token-abc123"},
    )
    assert response.status_code == 200

    foirequest.refresh_from_db()
    messages = list(FoiMessage.objects.filter(request=foirequest).order_by("timestamp"))
    assert len(messages) == 2
    reply = messages[1]
    assert "auto-reply" in reply.tag_set
    assert reply.content_hidden is True


@pytest.mark.django_db(transaction=True)
@override_settings(
    EMAILCONNECT_WEBHOOK_TOKEN="test-token-abc123",
    CELERY_TASK_ALWAYS_EAGER=True,
    FOI_EMAIL_DOMAIN="in.publicinformation.ie",
)
def test_classified_autoreply_is_tagged_and_hidden(foirequest):
    client = Client()
    url = reverse("emailconnect-webhook")
    payload = _load("reply_autoreply_classified.json")

    response = client.post(
        url,
        data=json.dumps(payload),
        content_type="application/json",
        headers={"Authorization": "Bearer test-token-abc123"},
    )
    assert response.status_code == 200

    foirequest.refresh_from_db()
    reply = list(FoiMessage.objects.filter(request=foirequest).order_by("timestamp"))[1]
    assert "auto-reply" in reply.tag_set
    assert reply.content_hidden is True


@pytest.mark.django_db(transaction=True)
@override_settings(
    EMAILCONNECT_WEBHOOK_TOKEN="test-token-abc123",
    CELERY_TASK_ALWAYS_EAGER=True,
    FOI_EMAIL_DOMAIN="in.publicinformation.ie",
)
def test_classified_bounce_is_tagged_and_hidden(foirequest):
    client = Client()
    url = reverse("emailconnect-webhook")
    payload = _load("reply_bounce_classified.json")

    response = client.post(
        url,
        data=json.dumps(payload),
        content_type="application/json",
        headers={"Authorization": "Bearer test-token-abc123"},
    )
    assert response.status_code == 200

    foirequest.refresh_from_db()
    reply = list(FoiMessage.objects.filter(request=foirequest).order_by("timestamp"))[1]
    assert "bounce" in reply.tag_set
    assert reply.content_hidden is True


@pytest.mark.django_db(transaction=True)
@override_settings(
    EMAILCONNECT_WEBHOOK_TOKEN="test-token-abc123",
    CELERY_TASK_ALWAYS_EAGER=True,
    FOI_EMAIL_DOMAIN="in.publicinformation.ie",
)
def test_spam_classified_mail_never_reaches_request_thread(foirequest):
    client = Client()
    url = reverse("emailconnect-webhook")
    payload = _load("reply_spam_classified.json")

    response = client.post(
        url,
        data=json.dumps(payload),
        content_type="application/json",
        headers={"Authorization": "Bearer test-token-abc123"},
    )
    assert response.status_code == 200

    foirequest.refresh_from_db()
    messages = list(FoiMessage.objects.filter(request=foirequest))
    # only the factory-created initial message — no spam message attached
    assert len(messages) == 1

    deferred = DeferredMessage.objects.get(
        recipient="request-42@in.publicinformation.ie"
    )
    assert deferred.spam is True
    assert deferred.request is None


@pytest.mark.django_db(transaction=True)
@override_settings(
    EMAILCONNECT_WEBHOOK_TOKEN="test-token-abc123",
    CELERY_TASK_ALWAYS_EAGER=True,
    FOI_EMAIL_DOMAIN="in.publicinformation.ie",
)
def test_unmatched_reply_lands_in_deferred_queue_not_crash(foirequest):
    client = Client()
    url = reverse("emailconnect-webhook")
    payload = _load("reply_unmatched.json")

    response = client.post(
        url,
        data=json.dumps(payload),
        content_type="application/json",
        headers={"Authorization": "Bearer test-token-abc123"},
    )
    assert response.status_code == 200

    deferred = DeferredMessage.objects.get(
        recipient="request-9999@in.publicinformation.ie"
    )
    assert deferred.request is None
    # Froide's create_deferred() is called here (foi_mail.py _deliver_mail's
    # except DeferredMessageNeeded branch) without a spam= argument, so the
    # field is explicitly set to None rather than falling back to the model's
    # default=False (Django only applies field defaults when the kwarg is
    # omitted entirely from .create(), not when it's passed as None).
    assert deferred.spam is None
    assert deferred.delivered is False
    # No message attached to the unrelated existing request
    foirequest.refresh_from_db()
    assert FoiMessage.objects.filter(request=foirequest).count() == 1
