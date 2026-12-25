from django.contrib.sites.models import Site
from django.urls import reverse

import pytest

from froide.account.factories import UserFactory
from froide.foirequest.tests.factories import (
    FoiMessageFactory,
    FoiProjectFactory,
    FoiRequestFactory,
)
from froide.team.tests import TeamFactory, TeamMembershipFactory

SET_TEAM_PAGES = ["foirequest-set_team", "foirequest-project_set_team"]


@pytest.fixture
def user(client):
    user = UserFactory()
    client.force_login(user)
    return user


@pytest.fixture
def team(user):
    return TeamMembershipFactory(user=user, role="owner").team


def make_object(url_name, **kwargs):
    if url_name == "foirequest-set_team":
        obj = FoiRequestFactory(**kwargs)
        # The request page needs at least one message to render
        FoiMessageFactory(request=obj)
        return obj
    return FoiProjectFactory(site=Site.objects.get_current(), **kwargs)


@pytest.mark.django_db
@pytest.mark.parametrize("method", ["get", "post"])
@pytest.mark.parametrize("url_name", SET_TEAM_PAGES)
def test_set_team_pages_off_when_disabled(
    settings, client, user, team, url_name, method
):
    settings.DISABLED_FEATURES = {"team"}
    obj = make_object(url_name, user=user)

    response = getattr(client, method)(
        reverse(url_name, kwargs={"slug": obj.slug}),
        {"team": team.pk} if method == "post" else {},
    )

    assert response.status_code == 404
    obj.refresh_from_db()
    assert obj.team is None


@pytest.mark.django_db
@pytest.mark.parametrize("url_name", SET_TEAM_PAGES)
def test_set_team_pages_work_when_enabled(settings, client, user, team, url_name):
    settings.DISABLED_FEATURES = set()
    obj = make_object(url_name, user=user)
    url = reverse(url_name, kwargs={"slug": obj.slug})

    assert client.get(url).status_code == 302
    assert client.post(url, {"team": team.pk}).status_code == 302

    obj.refresh_from_db()
    assert obj.team == team


@pytest.mark.django_db
@pytest.mark.parametrize("disabled", [True, False])
@pytest.mark.parametrize("url_name", SET_TEAM_PAGES)
def test_set_team_form_follows_switch(settings, client, user, url_name, disabled):
    settings.DISABLED_FEATURES = {"team"} if disabled else set()
    obj = make_object(url_name, user=user)

    response = client.get(obj.get_absolute_url())

    assert response.status_code == 200
    action = reverse(url_name, kwargs={"slug": obj.slug})
    assert (action in response.content.decode()) is not disabled
    assert (reverse("team-list") in response.content.decode()) is not disabled


@pytest.mark.django_db
@pytest.mark.parametrize("url_name", SET_TEAM_PAGES)
def test_assigned_team_keeps_access_when_disabled(settings, client, user, url_name):
    settings.DISABLED_FEATURES = {"team"}
    team = TeamFactory()
    TeamMembershipFactory(user=user, team=team)
    private = {"public": False}
    if url_name == "foirequest-set_team":
        private["visibility"] = 1
    obj = make_object(url_name, team=team, **private)

    response = client.get(obj.get_absolute_url())

    assert response.status_code == 200
