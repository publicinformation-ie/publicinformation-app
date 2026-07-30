from datetime import date
from unittest import mock

from django.urls import reverse

import pytest

from froide.foirequest.models import FoiRequest
from froide.foirequest.tests.factories import (
    FoiMessageFactory,
    FoiRequestFactory,
    UserFactory,
)
from froide.seeding.seeder import create_draft_request
from froide.seeding.tests.pdfs import PDF_WITH_TEXT, PDF_WITHOUT_TEXT

pytestmark = pytest.mark.django_db


def make_draft(user, seed_world, title="A draft request"):
    return create_draft_request(
        user=user,
        public_body=seed_world["body"],
        title=title,
        request_text="I request the following records...",
        request_date=date(2026, 1, 10),
    )


# --- permission gate -------------------------------------------------------


def test_create_view_403s_for_a_logged_in_untrusted_user(client, seed_world):
    client.force_login(seed_world["user"])  # is_trusted defaults to False

    response = client.get(reverse("seeding-create_request"))

    assert response.status_code == 403


def test_create_view_redirects_an_anonymous_user_to_login(client, db):
    response = client.get(reverse("seeding-create_request"))

    assert response.status_code == 302
    assert "login" in response["Location"]


def test_drafts_view_403s_for_a_logged_in_untrusted_user(client, seed_world):
    client.force_login(seed_world["user"])

    assert client.get(reverse("seeding-drafts")).status_code == 403


def test_upload_view_403s_for_a_logged_in_untrusted_user(
    client, seed_world, trusted_user
):
    draft = make_draft(trusted_user, seed_world)
    client.force_login(seed_world["user"])

    url = reverse("seeding-upload_response", kwargs={"pk": draft.pk})

    assert client.get(url).status_code == 403


# --- step 1 ----------------------------------------------------------------


def test_step_one_creates_a_hidden_draft_and_redirects_to_step_two(
    client, seed_world, trusted_user
):
    client.force_login(trusted_user)

    response = client.post(
        reverse("seeding-create_request"),
        {
            "title": "Records about hospital waiting lists",
            "public_body": str(seed_world["body"].pk),
            "request_date": "2026-01-10",
            "request_text": "Under the FOI Act 2014, I request...",
        },
    )

    foirequest = FoiRequest.objects.get(title="Records about hospital waiting lists")
    assert foirequest.public is False
    assert foirequest.user == trusted_user
    assert response.status_code == 302
    assert response["Location"] == reverse(
        "seeding-upload_response", kwargs={"pk": foirequest.pk}
    )


def test_step_one_redisplays_the_form_when_fields_are_missing(client, trusted_user):
    client.force_login(trusted_user)

    response = client.post(reverse("seeding-create_request"), {})

    assert response.status_code == 200
    assert FoiRequest.objects.count() == 0
    assert "request_text" in response.context["form"].errors


# --- drafts list -----------------------------------------------------------


def test_drafts_view_lists_only_the_requesting_users_own_drafts(
    client, seed_world, trusted_user
):
    mine = make_draft(trusted_user, seed_world, title="Mine")
    other = UserFactory.create(
        username="other-trusted", email="other-trusted@example.com", is_trusted=True
    )
    make_draft(other, seed_world, title="Theirs")
    client.force_login(trusted_user)

    response = client.get(reverse("seeding-drafts"))

    assert [r.pk for r in response.context["object_list"]] == [mine.pk]


def test_drafts_view_excludes_published_requests(client, seed_world, trusted_user):
    published = make_draft(trusted_user, seed_world, title="Already out")
    FoiRequest.objects.filter(pk=published.pk).update(public=True, visibility=2)
    client.force_login(trusted_user)

    response = client.get(reverse("seeding-drafts"))

    assert list(response.context["object_list"]) == []


def test_drafts_view_excludes_real_private_requests_not_made_by_this_pipeline(
    client, trusted_user
):
    """`public=False` alone also matches a trusted user's genuine embargoed or
    private FOI requests, not just seeded drafts (see `determine_visibility()`
    in `froide.foirequest.models.request`). Only requests matching the
    IMPORT-only heuristic `is_seeded_draft()` uses should show up here — else
    the "Add response" link would 403 via `is_seeded_draft` if clicked."""
    private_request = FoiRequestFactory.create(user=trusted_user, public=False)
    FoiMessageFactory.create(request=private_request, sender_user=trusted_user)
    client.force_login(trusted_user)

    response = client.get(reverse("seeding-drafts"))

    assert list(response.context["object_list"]) == []


# --- step 2 ----------------------------------------------------------------


def post_response(client, draft, upload_urls, **overrides):
    data = {
        "response_date": "2026-02-04",
        "response_text": "Please find the records attached.",
        "resolution": "successful",
        "reviewed": "on",
        "uploads": upload_urls,
    }
    data.update(overrides)
    return client.post(
        reverse("seeding-upload_response", kwargs={"pk": draft.pk}), data
    )


def upload_url(upload):
    return reverse("api:upload-detail", kwargs={"guid": str(upload.guid)})


def test_step_two_publishes_the_request(
    client, seed_world, trusted_user, make_upload, django_capture_on_commit_callbacks
):
    draft = make_draft(trusted_user, seed_world)
    upload = make_upload(trusted_user, "response.pdf", PDF_WITH_TEXT)
    client.force_login(trusted_user)

    with mock.patch("filingcabinet.tasks.process_document_task.delay"):
        with django_capture_on_commit_callbacks(execute=True):
            response = post_response(client, draft, [upload_url(upload)])

    draft.refresh_from_db()
    assert response.status_code == 302
    assert response["Location"] == draft.get_absolute_url()
    assert draft.public is True
    assert draft.resolution == "successful"
    draft._messages = None
    attachment = draft.messages[1].foiattachment_set.get()
    assert attachment.name == "response.pdf"


def test_step_two_blocks_publish_and_names_a_textless_pdf(
    client, seed_world, trusted_user, make_upload
):
    draft = make_draft(trusted_user, seed_world)
    upload = make_upload(trusted_user, "scanned.pdf", PDF_WITHOUT_TEXT)
    client.force_login(trusted_user)

    response = post_response(client, draft, [upload_url(upload)])

    draft.refresh_from_db()
    assert response.status_code == 200
    assert draft.public is False
    draft._messages = None
    assert len(draft.messages) == 1
    assert "scanned.pdf" in response.content.decode()


def test_step_two_blocks_publish_when_the_attestation_is_unticked(
    client, seed_world, trusted_user, make_upload
):
    draft = make_draft(trusted_user, seed_world)
    upload = make_upload(trusted_user, "response.pdf", PDF_WITH_TEXT)
    client.force_login(trusted_user)

    response = post_response(client, draft, [upload_url(upload)], reviewed="")

    draft.refresh_from_db()
    assert response.status_code == 200
    assert draft.public is False


def test_step_two_403s_on_someone_elses_draft(
    client, seed_world, trusted_user, make_upload
):
    other = UserFactory.create(
        username="other-trusted2", email="other-trusted2@example.com", is_trusted=True
    )
    draft = make_draft(other, seed_world)
    upload = make_upload(trusted_user, "response.pdf", PDF_WITH_TEXT)
    client.force_login(trusted_user)

    assert post_response(client, draft, [upload_url(upload)]).status_code == 403


def test_step_two_403s_on_an_already_published_request(
    client, seed_world, trusted_user
):
    draft = make_draft(trusted_user, seed_world)
    FoiRequest.objects.filter(pk=draft.pk).update(public=True, visibility=2)
    client.force_login(trusted_user)

    url = reverse("seeding-upload_response", kwargs={"pk": draft.pk})

    assert client.get(url).status_code == 403


def test_the_account_page_links_to_seeding_only_for_trusted_users(
    client, seed_world, trusted_user
):
    account_url = reverse("account-show")
    seeding_url = reverse("seeding-drafts")

    client.force_login(trusted_user)
    assert seeding_url in client.get(account_url, follow=True).content.decode()

    client.force_login(seed_world["user"])
    assert seeding_url not in client.get(account_url, follow=True).content.decode()
