from django.urls import reverse

import pytest

from froide.account.factories import UserFactory
from froide.features.tests.test_features import ALL_DISABLED
from froide.foirequest.models import FoiRequest


@pytest.fixture
def all_disabled(settings):
    settings.DISABLED_FEATURES = set(ALL_DISABLED)


def login_as(client, who, req):
    if who == "owner":
        client.force_login(req.user)
    elif who == "staff":
        client.force_login(UserFactory(is_staff=True, is_superuser=True))


@pytest.mark.django_db
@pytest.mark.parametrize("who", ["anonymous", "owner", "staff"])
def test_request_page_renders_with_all_disabled(all_disabled, world, client, who):
    req = FoiRequest.objects.filter(public=True).first()
    login_as(client, who, req)
    response = client.get(req.get_absolute_url())
    assert response.status_code == 200
    content = response.content.decode()
    assert 'id="comments-' not in content
    assert "Assign team to request" not in content
    assert "FOI site for" not in content


@pytest.mark.django_db
def test_request_list_has_no_search_alert_form(all_disabled, world, client):
    response = client.get(reverse("foirequest-list"))
    assert response.status_code == 200
    assert "searchalert-form" not in response.content.decode()


@pytest.mark.django_db
def test_account_settings_has_no_oauth_links(all_disabled, world, client):
    req = FoiRequest.objects.all()[0]
    client.force_login(req.user)
    response = client.get(reverse("account-settings"))
    assert response.status_code == 200
    content = response.content.decode()
    assert reverse("oauth2_provider:list") not in content
    assert reverse("oauth2_provider:authorized-token-list") not in content


@pytest.mark.django_db
def test_markup_returns_when_enabled(settings, world, client):
    settings.DISABLED_FEATURES = set()
    req = FoiRequest.objects.filter(public=True).first()
    client.force_login(req.user)
    content = client.get(req.get_absolute_url()).content.decode()
    assert 'id="comments-' in content
    assert "Assign team to request" in content


@pytest.mark.django_db
def test_search_alert_form_returns_when_enabled(settings, world, client):
    settings.DISABLED_FEATURES = set()
    response = client.get(reverse("foirequest-list"))
    assert "searchalert-form" in response.content.decode()
