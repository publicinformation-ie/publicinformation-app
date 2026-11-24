from django.template import Context, Template
from django.test import RequestFactory
from django.urls import reverse

import pytest

from froide.account.factories import UserFactory
from froide.account.menu import menu_registry
from froide.features.utils import feature_enabled
from froide.settings import Base

ALL_DISABLED = {
    "proof",
    "comments",
    "searchalert",
    "team",
    "organization",
    "foisite",
    "oauth_apps",
}


@pytest.fixture
def all_disabled(settings):
    settings.DISABLED_FEATURES = set(ALL_DISABLED)


@pytest.fixture
def logged_in(client):
    user = UserFactory()
    client.force_login(user)
    return user


def menu_labels(user):
    request = RequestFactory().get("/")
    request.user = user
    sections = menu_registry.get_menu_items(request)
    return {str(i.label) for items in sections.values() for i in items}


def test_base_default_disabled_set():
    assert set(Base.DISABLED_FEATURES.value) == ALL_DISABLED


def test_feature_enabled_reads_settings_live(settings):
    settings.DISABLED_FEATURES = {"proof"}
    assert feature_enabled("proof") is False
    settings.DISABLED_FEATURES = set()
    assert feature_enabled("proof") is True


@pytest.mark.django_db
def test_disabled_view_404s_before_login_redirect(all_disabled, client):
    response = client.post(reverse("proof-add"))
    assert response.status_code == 404
    response = client.get(reverse("team-list"))
    assert response.status_code == 404


@pytest.mark.django_db
@pytest.mark.parametrize(
    "url_name,method",
    [
        ("proof-add", "post"),
        ("comments-post-comment", "post"),
        ("searchalert:list", "get"),
        ("team-list", "get"),
        ("organization-list", "get"),
        ("oauth2_provider:list", "get"),
    ],
)
def test_each_disabled_feature_404s(all_disabled, client, logged_in, url_name, method):
    response = getattr(client, method)(reverse(url_name))
    assert response.status_code == 404


@pytest.mark.django_db
def test_enabled_feature_not_blocked(settings, client, logged_in):
    settings.DISABLED_FEATURES = set()
    assert client.get(reverse("team-list")).status_code != 404


@pytest.mark.django_db
def test_menu_hides_team_and_org(all_disabled):
    labels = menu_labels(UserFactory())
    assert "My teams" not in labels
    assert "My organizations" not in labels
    assert "Settings" in labels


@pytest.mark.django_db
def test_reenabled_feature_restores_menu_and_view(settings, client, logged_in):
    settings.DISABLED_FEATURES = set(ALL_DISABLED)
    assert client.get(reverse("team-list")).status_code == 404
    settings.DISABLED_FEATURES = set()
    labels = menu_labels(logged_in)
    assert "My teams" in labels
    assert "My organizations" in labels
    assert client.get(reverse("team-list")).status_code != 404


def test_context_processor_absent_renders_feature():
    out = Template(
        '{% if "proof" in disabled_features %}{% else %}X{% endif %}'
    ).render(Context({}))
    assert out == "X"
