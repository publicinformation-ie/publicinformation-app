from django.urls import reverse

import pytest

from froide.foirequest.tests.factories import FoiRequestFactory


@pytest.mark.django_db
@pytest.mark.parametrize("url_name", ["foirequest-feed", "foirequest-feed_atom"])
def test_request_feeds_work_with_disabled_features(client, settings, url_name):
    settings.DISABLED_FEATURES = {"proof"}
    foirequest = FoiRequestFactory()

    response = client.get(reverse(url_name, kwargs={"slug": foirequest.slug}))

    assert response.status_code == 200
