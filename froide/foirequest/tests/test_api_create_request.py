"""The request creation API applies the same checks as the web form."""

from django.contrib.auth.models import Permission
from django.contrib.contenttypes.models import ContentType
from django.urls import reverse

import pytest

from froide.foirequest.forms.request import MAX_BODY_LENGTH
from froide.foirequest.models import FoiProject, FoiRequest
from froide.publicbody.factories import PublicBodyFactory


@pytest.fixture
def requester(client, user_factory):
    user = user_factory()
    client.force_login(user)
    return user


def post_request(client, publicbodies, **kwargs):
    data = {
        "publicbodies": [pb.pk for pb in publicbodies],
        "subject": "Public lighting consultation",
        "body": "Please send me the consultation responses.",
        **kwargs,
    }
    return client.post(
        reverse("api:request-list"), data, content_type="application/json"
    )


def grant_create_batch(user):
    content_type = ContentType.objects.get_for_model(FoiRequest)
    user.user_permissions.add(
        Permission.objects.get(content_type=content_type, codename="create_batch")
    )


@pytest.mark.django_db
def test_several_public_bodies_need_batch_permission(world, client, requester):
    response = post_request(client, [PublicBodyFactory(), PublicBodyFactory()])

    assert response.status_code == 403
    assert not FoiProject.objects.filter(user=requester).exists()


@pytest.mark.django_db
def test_several_public_bodies_with_batch_permission(world, client, requester):
    grant_create_batch(requester)

    response = post_request(client, [PublicBodyFactory(), PublicBodyFactory()])

    assert response.status_code == 201
    assert FoiProject.objects.get(user=requester).publicbodies.count() == 2


@pytest.mark.django_db
def test_body_over_limit_is_refused(world, client, requester):
    response = post_request(
        client, [PublicBodyFactory()], body="x" * (MAX_BODY_LENGTH + 1)
    )

    assert response.status_code == 400
    assert str(MAX_BODY_LENGTH) in response.json()["body"][0]
    assert not FoiRequest.objects.filter(user=requester).exists()


@pytest.mark.django_db
@pytest.mark.parametrize("full_text", [False, True])
def test_body_at_limit_is_accepted(world, client, requester, full_text):
    # The limit counts the user's text only, not the letter template
    response = post_request(
        client, [PublicBodyFactory()], body="x" * MAX_BODY_LENGTH, full_text=full_text
    )

    assert response.status_code == 201


@pytest.mark.django_db
def test_trusted_user_may_exceed_body_limit(world, client, requester):
    requester.is_trusted = True
    requester.save()

    response = post_request(
        client, [PublicBodyFactory()], body="x" * (MAX_BODY_LENGTH + 1)
    )

    assert response.status_code == 201


@pytest.mark.django_db
@pytest.mark.parametrize("batch", [False, True])
def test_public_body_without_email_is_refused(world, client, requester, batch):
    publicbodies = [PublicBodyFactory(email="")]
    if batch:
        grant_create_batch(requester)
        publicbodies.append(PublicBodyFactory())

    response = post_request(client, publicbodies)

    assert response.status_code == 400
    assert "publicbodies" in response.json()
    assert not FoiRequest.objects.filter(user=requester).exists()
    assert not FoiProject.objects.filter(user=requester).exists()
