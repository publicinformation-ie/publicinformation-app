"""A practice request can't be made public."""

# The fixtures imported from test_outside_practice look like redefinitions
# ruff: noqa: F811

from datetime import date

from django.contrib import admin
from django.contrib.messages import get_messages
from django.forms.models import model_to_dict
from django.urls import reverse

import pytest

from froide.foirequest.models import FoiProject, FoiRequest
from froide.foirequest.tests.factories import FoiMessageFactory
from froide.publicbody.models import PublicBody
from froide.seeding.forms import SeededRequestForm
from froide.seeding.seeder import create_draft_request, is_seeded_draft

from .test_outside_practice import _post_data, real_body, seeded, user  # noqa: F401

PRIVATE = FoiRequest.VISIBILITY.VISIBLE_TO_REQUESTER
PUBLIC = FoiRequest.VISIBILITY.VISIBLE_TO_PUBLIC


@pytest.fixture
def practice_request(seeded, client, user):
    client.force_login(user)
    client.post(reverse("practice-make_request"), _post_data())
    return FoiRequest.objects.get()


@pytest.fixture
def ordinary_request(practice_request, real_body, client):
    data = _post_data(publicbody=real_body.pk, subject="Lock records", public="False")
    client.post(reverse("foirequest-make_request"), data)
    return FoiRequest.objects.get(public_body=real_body)


@pytest.fixture
def project(user, practice_request, ordinary_request):
    project = FoiProject.objects.create(
        title="Canals", slug="canals", user=user, site_id=1
    )
    project.add_requests(
        FoiRequest.objects.filter(pk__in=[practice_request.pk, ordinary_request.pk])
    )
    return project


@pytest.fixture
def admin_client(client, django_user_model):
    admin = django_user_model.objects.create_superuser(
        username="boss", email="boss@example.invalid", password="secret123"
    )
    client.force_login(admin)
    return client


def assert_private(foirequest):
    foirequest.refresh_from_db()
    assert foirequest.public is False
    assert foirequest.visibility == PRIVATE


def assert_public(foirequest):
    foirequest.refresh_from_db()
    assert foirequest.public is True
    assert foirequest.visibility == PUBLIC


def messages_of(response):
    return " ".join(str(m) for m in get_messages(response.wsgi_request))


def make_public_url(foirequest):
    return reverse("foirequest-make_public", kwargs={"slug": foirequest.slug})


def test_make_public_view_refuses_with_a_message(practice_request, client):
    response = client.post(make_public_url(practice_request), follow=True)

    assert response.status_code == 200
    assert "practice request can" in messages_of(response)
    assert_private(practice_request)


def test_make_public_view_for_an_ordinary_request(ordinary_request, client):
    response = client.post(make_public_url(ordinary_request))

    assert response.status_code == 302
    assert_public(ordinary_request)


@pytest.mark.parametrize("page", ["request", "list"])
def test_publish_button_only_for_ordinary_requests(
    practice_request, ordinary_request, client, settings, page
):
    if page == "list":
        settings.FROIDE_SEARCH_ENABLED = False
        content = client.get(reverse("account-requests")).content.decode()
    else:
        content = "".join(
            client.get(r.get_absolute_url()).content.decode()
            for r in (practice_request, ordinary_request)
        )

    assert make_public_url(ordinary_request) in content
    assert make_public_url(practice_request) not in content


@pytest.mark.parametrize("project_public", [False, True])
def test_publishing_a_project_skips_practice_requests(
    project, practice_request, ordinary_request, client, project_public
):
    FoiProject.objects.filter(pk=project.pk).update(public=project_public)

    response = client.post(
        reverse("foirequest-project_make_public", kwargs={"slug": project.slug}),
        {"publish_requests": "on"},
    )

    assert response.status_code == 302
    assert "practice request can" in messages_of(response)
    assert_private(practice_request)
    assert_public(ordinary_request)


def execute(client, project, requests, **data):
    url = reverse("foirequest-project_execute_action", kwargs={"slug": project.slug})
    return client.post(
        url,
        {"action": "publish", "foirequest": [r.pk for r in requests], **data},
    )


def test_publish_action_refuses_a_selection_with_a_practice_request(
    project, practice_request, ordinary_request, client
):
    response = execute(client, project, [practice_request, ordinary_request])

    assert response.status_code == 200
    assert "practice request can" in response.content.decode()
    assert_private(practice_request)
    assert_private(ordinary_request)


def test_publish_action_for_ordinary_requests(project, ordinary_request, client):
    response = execute(client, project, [ordinary_request])

    assert response.status_code == 302
    assert_public(ordinary_request)


def test_project_page_offers_no_publishing_for_practice_requests_alone(
    project, ordinary_request, client
):
    url = reverse("foirequest-project_make_public", kwargs={"slug": project.slug})
    FoiProject.objects.filter(pk=project.pk).update(public=True)
    assert url in client.get(project.get_absolute_url()).content.decode()

    ordinary_request.make_public()

    assert url not in client.get(project.get_absolute_url()).content.decode()


def test_choosing_the_practice_body_later_makes_the_request_private(
    ordinary_request,
    seeded,
):
    ordinary_request.public = True
    ordinary_request.public_body = seeded

    ordinary_request.set_status_after_change()
    ordinary_request.save()

    assert_private(ordinary_request)


@pytest.mark.parametrize("action", ["publish", "unpublish_permanently"])
def test_admin_actions_skip_practice_requests(
    practice_request, ordinary_request, admin_client, action
):
    response = admin_client.post(
        reverse("admin:foirequest_foirequest_changelist"),
        {
            "action": action,
            "_selected_action": [practice_request.pk, ordinary_request.pk],
        },
    )

    assert "practice request can" in messages_of(response)
    assert_private(practice_request)
    ordinary_request.refresh_from_db()
    assert ordinary_request.public is True


def test_admin_project_publish_skips_practice_requests(
    project, practice_request, ordinary_request, admin_client
):
    admin_client.post(
        reverse("admin:foirequest_foiproject_changelist"),
        {"action": "publish", "_selected_action": [project.pk]},
    )

    assert_private(practice_request)
    assert_public(ordinary_request)


@pytest.mark.parametrize(
    "data",
    [{"public": True}, {"visibility": PUBLIC}],
    ids=["public", "visibility"],
)
def test_admin_form_refuses_a_public_practice_request(
    practice_request, rf, django_user_model, data
):
    model_admin = admin.site._registry[FoiRequest]
    request = rf.get("/")
    request.user = django_user_model.objects.create_superuser(
        username="boss", email="boss@example.invalid", password="secret123"
    )
    form_class = model_admin.get_form(request, practice_request)
    values = model_to_dict(practice_request)
    values.update(data, tags="")

    form = form_class(data=values, instance=practice_request)

    assert any("practice request can" in e for e in form.non_field_errors())


def test_seeding_refuses_the_practice_body(seeded):
    form = SeededRequestForm(
        data={
            "title": "Canals",
            "public_body": seeded.pk,
            "request_date": "2026-01-10",
            "request_text": "Records please",
        }
    )

    assert "public_body" in form.errors


def test_a_practice_request_is_not_a_publishable_seeded_draft(
    seeded,
    user,
):
    draft = create_draft_request(
        user=user,
        public_body=seeded,
        title="Canals",
        request_text="Records please",
        request_date=date(2026, 1, 10),
    )

    assert not is_seeded_draft(draft, user)


def replace_bodies(client, sources, target):
    return client.post(
        reverse("admin:publicbody_publicbody_changelist"),
        {
            "action": "replace_publicbody",
            "_selected_action": [body.pk for body in sources],
            "obj": target.pk,
        },
    )


@pytest.mark.parametrize("practice_is", ["target", "source"])
def test_admin_replace_refuses_the_practice_body(
    ordinary_request, practice_request, seeded, real_body, admin_client, practice_is
):
    ordinary_request.make_public()
    bodies = [real_body, seeded]
    if practice_is == "source":
        bodies.reverse()
    source, target = bodies

    response = replace_bodies(admin_client, [source], target)

    text = messages_of(response)
    assert "practice authority can" in text
    assert "Successfully" not in text
    ordinary_request.refresh_from_db()
    practice_request.refresh_from_db()
    assert ordinary_request.public_body == real_body
    assert practice_request.public_body == seeded


def test_admin_replace_for_ordinary_bodies(ordinary_request, real_body, admin_client):
    other = PublicBody.objects.create(
        name="Department of Other Things",
        slug="other-things",
        email="other@example.invalid",
        confirmed=True,
        jurisdiction=real_body.jurisdiction,
        site_id=1,
    )

    response = replace_bodies(admin_client, [real_body], other)

    assert "Successfully" in messages_of(response)
    ordinary_request.refresh_from_db()
    assert ordinary_request.public_body == other


def delete_bodies(client, bodies, how):
    if how == "single":
        url = reverse("admin:publicbody_publicbody_delete", args=[bodies[0].pk])
        return client.post(url, {"post": "yes"})
    return client.post(
        reverse("admin:publicbody_publicbody_changelist"),
        {
            "action": "delete_selected",
            "_selected_action": [body.pk for body in bodies],
            "post": "yes",
        },
    )


@pytest.mark.parametrize("how", ["single", "bulk"])
def test_admin_does_not_delete_the_practice_body(
    practice_request, seeded, admin_client, how
):
    response = delete_bodies(admin_client, [seeded], how)

    assert "cannot be deleted" in response.content.decode()
    assert PublicBody.objects.filter(pk=seeded.pk).exists()
    practice_request.refresh_from_db()
    assert practice_request.public_body == seeded


@pytest.mark.parametrize("how", ["single", "bulk"])
def test_admin_deletes_an_ordinary_body(real_body, admin_client, how):
    delete_bodies(admin_client, [real_body], how)

    assert not PublicBody.objects.filter(pk=real_body.pk).exists()


@pytest.mark.parametrize("action", ["publish", "unpublish_permanently"])
def test_admin_reports_no_success_when_nothing_changed(
    practice_request, admin_client, action
):
    response = admin_client.post(
        reverse("admin:foirequest_foirequest_changelist"),
        {"action": action, "_selected_action": [practice_request.pk]},
    )

    text = messages_of(response)
    assert "practice request can" in text
    assert "Selected requests are now" not in text


def test_admin_project_publish_says_practice_requests_were_skipped(
    project, admin_client
):
    response = admin_client.post(
        reverse("admin:foirequest_foiproject_changelist"),
        {"action": "publish", "_selected_action": [project.pk]},
    )

    assert "practice request can" in messages_of(response)


def test_project_page_offers_bulk_publishing_only_if_something_can_be_published(
    project, ordinary_request, client
):
    button = 'value="publish"'
    assert button in client.get(project.get_absolute_url()).content.decode()

    ordinary_request.make_public()

    assert button not in client.get(project.get_absolute_url()).content.decode()


def test_publish_confirmation_shows_the_refusal(
    project, practice_request, ordinary_request, client
):
    response = execute(
        client, project, [practice_request, ordinary_request], actionstep="initial"
    )

    assert "practice request can" in response.content.decode()
    assert_private(ordinary_request)


def test_publish_confirmation_for_ordinary_requests(project, ordinary_request, client):
    response = execute(client, project, [ordinary_request], actionstep="initial")

    assert response.status_code == 200
    assert "practice request can" not in response.content.decode()
    assert_private(ordinary_request)


def test_attachment_page_wording(practice_request, ordinary_request, client):
    wording = "even after the request is published"

    def page(foirequest):
        message = FoiMessageFactory.create(request=foirequest)
        url = reverse(
            "foirequest-manage_attachments",
            kwargs={"slug": foirequest.slug, "message_id": message.pk},
        )
        return client.get(url).content.decode()

    assert wording in page(ordinary_request)
    assert wording not in page(practice_request)
