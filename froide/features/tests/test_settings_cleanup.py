import pytest

from froide.settings import Base


def test_no_german_search_engine():
    assert "google.de" not in Base.FROIDE_CONFIG["search_engine_query"]


def test_no_dead_hilfe_urls():
    for value in Base.FROIDE_CONFIG["content_urls"].values():
        assert "/hilfe/" not in value
        assert value != "/help/"


def test_no_german_georegion_kinds():
    assert Base.FROIDE_CONFIG["filter_georegion_kinds"] == []


def test_subject_prefix():
    assert Base.EMAIL_SUBJECT_PREFIX.value == "[publicinformation.ie] "


@pytest.mark.django_db
def test_homepage_has_no_kb_teaser(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "kb-teaser" not in response.content.decode()
