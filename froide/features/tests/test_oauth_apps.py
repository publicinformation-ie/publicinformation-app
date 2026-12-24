import base64
import hashlib
from urllib.parse import parse_qs, urlparse

from django.urls import reverse

import pytest

from froide.account import oauth_urls
from froide.account.factories import UserFactory
from froide.account.models import Application

# Every application management page, taken from the URLconf so that new ones
# are covered without editing this test.
APPLICATION_URLS = [
    (p.name, "<int:pk>" in str(p.pattern))
    for p in oauth_urls.urlpatterns
    if str(p.pattern).startswith("applications/")
]


@pytest.fixture
def user(client):
    user = UserFactory()
    client.force_login(user)
    return user


def make_application(user, **kwargs):
    return Application.objects.create(
        user=user,
        client_type=Application.CLIENT_CONFIDENTIAL,
        authorization_grant_type=Application.GRANT_AUTHORIZATION_CODE,
        **kwargs,
    )


def app_url(name, needs_pk, application):
    args = [application.pk] if needs_pk else []
    return reverse(f"oauth2_provider:{name}", args=args)


def test_application_urls_are_collected():
    names = {name for name, _ in APPLICATION_URLS}
    assert {"list", "register", "detail", "update", "delete"} <= names


@pytest.mark.django_db
@pytest.mark.parametrize("method", ["get", "post"])
@pytest.mark.parametrize("name,needs_pk", APPLICATION_URLS)
def test_application_pages_off_when_disabled(
    settings, client, user, name, needs_pk, method
):
    settings.DISABLED_FEATURES = {"oauth_apps"}
    application = make_application(user, name="Existing")
    data = {
        "name": "Changed",
        "redirect_uris": "https://example.org/callback",
        "client_type": Application.CLIENT_CONFIDENTIAL,
        "authorization_grant_type": Application.GRANT_AUTHORIZATION_CODE,
        "client_secret": "secret",
    }

    response = getattr(client, method)(
        app_url(name, needs_pk, application), data if method == "post" else {}
    )

    assert response.status_code == 404
    assert list(Application.objects.values_list("name", flat=True)) == ["Existing"]


@pytest.mark.django_db
@pytest.mark.parametrize("name,needs_pk", APPLICATION_URLS)
def test_application_pages_work_when_enabled(settings, client, user, name, needs_pk):
    settings.DISABLED_FEATURES = set()
    application = make_application(user)

    response = client.get(app_url(name, needs_pk, application))

    assert response.status_code == 200


@pytest.mark.django_db
def test_registered_clients_keep_working_when_disabled(settings, client, user):
    settings.DISABLED_FEATURES = {"oauth_apps"}
    application = make_application(
        UserFactory(),
        redirect_uris="https://example.org/callback",
        client_secret="secret",
    )
    verifier = "v" * 64
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
        .rstrip(b"=")
        .decode()
    )
    params = {
        "response_type": "code",
        "client_id": application.client_id,
        "redirect_uri": "https://example.org/callback",
        "scope": "read:user",
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    authorize_url = reverse("oauth2_provider:authorize")

    assert client.get(authorize_url, params).status_code == 200

    response = client.post(authorize_url, {**params, "allow": "Authorize"})
    assert response.status_code == 302
    code = parse_qs(urlparse(response["Location"]).query)["code"][0]

    credentials = {"client_id": application.client_id, "client_secret": "secret"}
    response = client.post(
        reverse("oauth2_provider:token"),
        {
            **credentials,
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": "https://example.org/callback",
            "code_verifier": verifier,
        },
    )
    assert response.status_code == 200
    token = response.json()["access_token"]

    response = client.get(reverse("oauth2_provider:authorized-token-list"))
    assert response.status_code == 200

    response = client.post(
        reverse("oauth2_provider:revoke-token"), {**credentials, "token": token}
    )
    assert response.status_code == 200
    assert not user.oauth2_provider_accesstoken.filter(token=token).exists()


@pytest.mark.django_db
def test_user_can_remove_authorized_token_when_disabled(settings, client, user):
    settings.DISABLED_FEATURES = {"oauth_apps"}
    token = user.oauth2_provider_accesstoken.create(
        application=make_application(UserFactory()),
        token="token",
        expires="2099-01-01T00:00:00Z",
        scope="read:user",
    )

    response = client.post(
        reverse("oauth2_provider:authorized-token-delete", args=[token.pk])
    )

    assert response.status_code == 302
    assert not user.oauth2_provider_accesstoken.exists()
