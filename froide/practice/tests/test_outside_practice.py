"""The practice body can only be used through /practice/."""

from html.parser import HTMLParser

from django.core import mail
from django.core.management import call_command
from django.urls import reverse

import pytest

from froide.foirequest.models import FoiProject, FoiRequest, RequestDraft
from froide.practice.constants import PRACTICE_REQUEST_LIMIT
from froide.practice.predicates import get_practice_body
from froide.publicbody.models import Jurisdiction, PublicBody

FETCH = {"HTTP_X_REQUESTED_WITH": "fetch"}


@pytest.fixture
def seeded(db):
    call_command("seed_ireland_law")
    call_command("seed_practice_body")
    return get_practice_body()


@pytest.fixture
def real_body(seeded):
    return PublicBody.objects.create(
        name="Department of Real Things",
        slug="department-of-real-things",
        email="foi@example.invalid",
        confirmed=True,
        jurisdiction=Jurisdiction.objects.get(slug="ireland"),
        site_id=1,
    )


@pytest.fixture
def user(db, django_user_model):
    return django_user_model.objects.create_user(
        username="learner",
        email="learner@example.invalid",
        password="secret123",
    )


@pytest.fixture
def batch_user(db, django_user_model):
    return django_user_model.objects.create_superuser(
        username="batcher",
        email="batcher@example.invalid",
        password="secret123",
    )


def _post_data(**extra):
    data = {
        "subject": "Records about the fictional canal",
        "body": "Please send me all records about the fictional canal.",
        "public": "True",
        "address": "1 Test Street, Dublin",
        "terms": "on",
        "private": "True",
    }
    data.update(extra)
    return data


def _assert_nothing_created():
    assert not FoiRequest.objects.exists()
    assert not FoiProject.objects.exists()
    assert not RequestDraft.objects.exists()
    assert not mail.outbox


def _assert_points_to_practice(response):
    assert response.status_code == 400
    errors = response.context["request_form"].non_field_errors()
    assert any(reverse("practice-make_request") in e for e in errors)


def test_web_form_rejects_the_practice_body(seeded, client, user):
    client.force_login(user)
    response = client.post(
        reverse("foirequest-make_request"), _post_data(publicbody=seeded.pk)
    )
    _assert_points_to_practice(response)
    _assert_nothing_created()


def _make_draft(user, *publicbodies):
    draft = RequestDraft.objects.create(
        user=user,
        subject="Records about the fictional canal",
        body="Please send me all records about the fictional canal.",
    )
    draft.publicbodies.set(publicbodies)
    return draft


def test_sending_a_draft_rejects_the_practice_body(seeded, client, user):
    draft = _make_draft(user, seeded)
    client.force_login(user)
    response = client.post(
        reverse("foirequest-make_request"),
        _post_data(publicbody=seeded.pk, draft=draft.pk),
    )
    _assert_points_to_practice(response)
    assert not FoiRequest.objects.exists()
    assert not mail.outbox


def test_sending_a_prepared_batch_draft_rejects_the_practice_body(
    seeded, real_body, client, user
):
    # A user without batch permission sends the draft's own list of bodies.
    draft = _make_draft(user, real_body, seeded)
    client.force_login(user)
    response = client.post(
        reverse("foirequest-make_request"),
        _post_data(draft=draft.pk),
        **FETCH,
    )
    assert response.status_code == 400
    errors = response.json()["request_form"]["nonFieldErrors"]
    assert reverse("practice-make_request") in errors[0]
    assert not FoiRequest.objects.exists()
    assert not FoiProject.objects.exists()
    assert not mail.outbox


def test_web_form_rejects_the_practice_body_for_a_new_user(
    seeded, client, django_user_model
):
    response = client.post(
        reverse("foirequest-make_request"),
        _post_data(
            publicbody=seeded.pk,
            user_email="newcomer@example.invalid",
            first_name="New",
            last_name="Comer",
        ),
    )
    _assert_points_to_practice(response)
    assert not django_user_model.objects.filter(
        email="newcomer@example.invalid"
    ).exists()
    _assert_nothing_created()


def test_web_batch_request_rejects_the_practice_body(
    seeded, real_body, client, batch_user
):
    client.force_login(batch_user)
    response = client.post(
        reverse("foirequest-make_request"),
        _post_data(publicbody=[real_body.pk, seeded.pk]),
    )
    _assert_points_to_practice(response)
    _assert_nothing_created()


@pytest.mark.parametrize("batch", [False, True], ids=["single", "batch"])
def test_api_rejects_the_practice_body(seeded, real_body, client, batch_user, batch):
    client.force_login(batch_user)
    response = client.post(
        reverse("api:request-list"),
        {
            "publicbodies": [real_body.pk, seeded.pk] if batch else [seeded.pk],
            "subject": "Records about the fictional canal",
            "body": "Please send me all records about the fictional canal.",
        },
        content_type="application/json",
    )
    assert response.status_code == 400
    assert "publicbodies" in response.json()
    _assert_nothing_created()


@pytest.mark.parametrize("headers", [{}, FETCH], ids=["html", "fetch"])
def test_invalid_practice_submission_is_a_validation_error(
    seeded, client, user, headers
):
    client.force_login(user)
    response = client.post(
        reverse("practice-make_request"), _post_data(subject=""), **headers
    )
    assert response.status_code == 400
    _assert_nothing_created()


class SubmittingForms(HTMLParser):
    """Actions of the forms on a page that submit a request."""

    def __init__(self):
        super().__init__()
        self.actions = []
        self.current = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "form":
            self.current = attrs
        elif self.current is not None and (
            self.current.get("name") == "make_request"
            or attrs.get("name") in ("publicbody", "subject")
        ):
            self.actions.append(self.current["action"].split("#")[0])
            self.current = None

    def handle_endtag(self, tag):
        if tag == "form":
            self.current = None


def test_every_form_on_the_practice_page_submits_to_the_practice_view(
    seeded, client, user
):
    client.force_login(user)
    url = reverse("practice-make_request")
    parser = SubmittingForms()
    parser.feed(client.get(url).content.decode())
    # The script-driven form and the one inside <noscript>
    assert parser.actions == [url, url]

    response = client.post(url, _post_data(publicbody=seeded.pk), **FETCH)
    assert response.status_code == 302
    foirequest = FoiRequest.objects.get()
    assert foirequest.public_body == seeded
    assert foirequest.visibility == FoiRequest.VISIBILITY.VISIBLE_TO_REQUESTER


@pytest.mark.parametrize(
    "option", ["hide_draft", "hide_public", "hide_publicbody", "hide_similar"]
)
def test_practice_page_hides_options_it_does_not_offer(seeded, client, user, option):
    client.force_login(user)
    response = client.get(reverse("practice-make_request"))
    assert response.context["config"][option] is True


def _fetch_errors(response):
    assert response.status_code == 400
    assert response["Content-Type"] == "application/json"
    return response.json()["request_form"]["nonFieldErrors"]


@pytest.mark.parametrize("headers", [{}, FETCH], ids=["html", "fetch"])
def test_submission_over_the_limit(seeded, client, user, headers):
    client.force_login(user)
    url = reverse("practice-make_request")
    for _i in range(PRACTICE_REQUEST_LIMIT):
        client.post(url, _post_data())

    response = client.post(url, _post_data(), **headers)

    assert FoiRequest.objects.count() == PRACTICE_REQUEST_LIMIT
    if headers:
        assert str(PRACTICE_REQUEST_LIMIT) in str(_fetch_errors(response))
    else:
        assert response.status_code == 200
        assert "practice/cap_reached.html" in [t.name for t in response.templates]


def test_fetch_submission_after_login_expired(seeded, client):
    response = client.post(reverse("practice-make_request"), _post_data(), **FETCH)
    assert "reload this page" in str(_fetch_errors(response))
    _assert_nothing_created()


def test_plain_submission_after_login_expired(seeded, client):
    response = client.post(reverse("practice-make_request"), _post_data())
    assert response.status_code == 302
    assert reverse("account-login") in response["Location"]
    _assert_nothing_created()


@pytest.mark.parametrize("headers", [{}, FETCH], ids=["html", "fetch"])
def test_practice_body_without_email(seeded, client, user, headers):
    PublicBody.objects.filter(pk=seeded.pk).update(email="")
    client.force_login(user)
    response = client.post(reverse("practice-make_request"), _post_data(), **headers)
    assert response.status_code == 400
    _assert_nothing_created()


def test_request_this_too_is_not_offered_for_the_practice_body(
    seeded, client, user, django_user_model
):
    client.force_login(user)
    client.post(reverse("practice-make_request"), _post_data())
    original = FoiRequest.objects.get()
    FoiRequest.objects.filter(pk=original.pk).update(not_publishable=True)
    other = django_user_model.objects.create_user(
        username="other", email="other@example.invalid", password="secret123"
    )
    client.force_login(other)
    mail.outbox.clear()

    response = client.post(
        reverse("foirequest-make_same_request", kwargs={"slug": original.slug}),
        {"address": "1 Test Street, Dublin"},
    )

    assert response.status_code == 400
    assert FoiRequest.objects.count() == 1
    assert not mail.outbox


@pytest.mark.parametrize("route", ["publicbody_slug", "publicbody_ids", "query"])
def test_request_page_for_the_practice_body_redirects(seeded, client, user, route):
    client.force_login(user)
    if route == "query":
        url = reverse("foirequest-make_request") + "?publicbody=%s" % seeded.pk
    else:
        value = seeded.slug if route == "publicbody_slug" else str(seeded.pk)
        url = reverse("foirequest-make_request", kwargs={route: value})
    response = client.get(url)
    assert response.status_code == 302
    assert response["Location"] == reverse("practice-make_request")


def test_request_page_redirect_keeps_prefilled_text(seeded, client, user):
    client.force_login(user)
    response = client.get(
        reverse("foirequest-make_request"),
        {"publicbody": seeded.pk, "subject": "Canal & lock records"},
    )
    assert response.status_code == 302
    page = client.get(response["Location"])
    assert page.status_code == 200
    assert "publicbody=" not in response["Location"]
    assert page.context["request_form"].initial["subject"] == "Canal & lock records"


@pytest.mark.parametrize("headers", [{}, FETCH], ids=["html", "fetch"])
def test_no_draft_for_the_practice_body(seeded, client, user, headers):
    client.force_login(user)
    response = client.post(
        reverse("foirequest-make_request"),
        _post_data(publicbody=str(seeded.pk), save_draft="true"),
        **headers,
    )
    assert response.status_code == 400
    assert not RequestDraft.objects.exists()


def test_request_page_for_another_body_is_shown(real_body, client):
    url = reverse("foirequest-make_request", kwargs={"publicbody_slug": real_body.slug})
    assert client.get(url).status_code == 200
