import copy
import time as time_module

from django.contrib.auth.models import AnonymousUser
from django.test import Client, RequestFactory
from django.urls import reverse

import pytest

from froide.foirequest.tests.factories import FoiMessageFactory

from .forms import RedactionRequestForm
from .models import ProblemReport


@pytest.fixture
def spam_protection_enabled(settings):
    # The test settings (froide.settings.TestBase.FROIDE_CONFIG) disable
    # spam_protection by default so most tests don't have to fight honeypot/
    # timing/captcha fields. These tests specifically exist to prove that
    # protection is wired up, so they turn it back on.
    settings.FROIDE_CONFIG = copy.deepcopy(settings.FROIDE_CONFIG)
    settings.FROIDE_CONFIG["spam_protection"] = True


@pytest.mark.django_db
def test_redaction_request_form_creates_anonymous_report(spam_protection_enabled):
    message = FoiMessageFactory.create()
    request = RequestFactory().post("/")
    request.user = AnonymousUser()
    # RequestFactory defaults REMOTE_ADDR to 127.0.0.1, which
    # check_suspicious_ip() always treats as suspicious (helper/spam.py:38),
    # so the math-question captcha field is included and must be answered.

    form = RedactionRequestForm(
        data={
            "email": "affected-person@example.com",
            "description": "My phone number is in the attached PDF, please remove it.",
            "phone": "",  # honeypot, must stay empty
            "time": time_module.time() - 10,  # must be >5s old to pass the timing check
            "test": "7",  # answer to the captcha math question
        },
        message=message,
        request=request,
    )
    assert form.is_valid(), form.errors

    report = form.save()
    assert report.message == message
    assert report.user is None
    assert report.reporter_email == "affected-person@example.com"
    assert report.kind == ProblemReport.PROBLEM.REDACTION_NEEDED


@pytest.mark.django_db
def test_report_redaction_request_view_get_renders_form():
    message = FoiMessageFactory.create()
    client = Client()
    response = client.get(
        reverse("problem-redaction_request", kwargs={"message_pk": message.pk})
    )
    assert response.status_code == 200
    assert "form" in response.context


@pytest.mark.django_db
def test_report_redaction_request_view_post_creates_report(spam_protection_enabled):
    message = FoiMessageFactory.create()
    client = Client()
    response = client.post(
        reverse("problem-redaction_request", kwargs={"message_pk": message.pk}),
        {
            "email": "affected-person@example.com",
            "description": "Please remove my address from the attached letter.",
            "phone": "",  # honeypot, must stay empty
            "time": time_module.time() - 10,  # must be >5s old to pass the timing check
            "test": "7",  # answer to the captcha math question (Django test
            # client's REMOTE_ADDR is 127.0.0.1, always treated as suspicious)
        },
    )
    assert response.status_code == 302
    assert response["Location"] == reverse(
        "problem-redaction_request_done", kwargs={"message_pk": message.pk}
    )

    report = ProblemReport.objects.get(message=message)
    assert report.user is None
    assert report.reporter_email == "affected-person@example.com"
    assert report.kind == ProblemReport.PROBLEM.REDACTION_NEEDED


@pytest.mark.django_db
def test_report_redaction_request_view_blocks_honeypot_submission(
    spam_protection_enabled,
):
    message = FoiMessageFactory.create()
    client = Client()
    response = client.post(
        reverse("problem-redaction_request", kwargs={"message_pk": message.pk}),
        {
            "email": "affected-person@example.com",
            "description": "Please remove my address from the attached letter.",
            "phone": "I am a bot",  # honeypot filled in — must be rejected
            "time": time_module.time() - 10,
            "test": "7",
        },
    )
    assert response.status_code == 200  # re-rendered with a validation error
    assert ProblemReport.objects.count() == 0
