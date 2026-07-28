from django.urls import reverse

import pytest


@pytest.mark.django_db
def test_the_takedown_page_is_public(client):
    response = client.get(reverse("takedown"))

    assert response.status_code == 200


@pytest.mark.django_db
def test_the_takedown_page_states_a_contact_route_and_a_commitment(client, settings):
    settings.SITE_EMAIL = "info@publicinformation.ie"

    content = client.get(reverse("takedown")).content.decode()

    assert "info@publicinformation.ie" in content
    assert "five working days" in content


@pytest.mark.django_db
def test_the_footer_links_to_the_takedown_page(client):
    content = client.get("/").content.decode()

    assert reverse("takedown") in content
