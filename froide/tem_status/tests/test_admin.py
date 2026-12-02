from django.urls import reverse

import pytest

from froide.account.factories import UserFactory
from froide.foirequest.tests.factories import FoiMessageFactory

from ..models import TemDeliveryStatus

URL = "admin:tem_status_temdeliverystatus_changelist"


@pytest.mark.django_db
def test_admin_changelist_loads(client):
    message = FoiMessageFactory.create()
    TemDeliveryStatus.objects.create(
        message=message,
        provider_message_id="00000000-0000-4000-8000-000000000001",
        provider_status="sent",
    )
    user = UserFactory.create(is_staff=True, is_superuser=True)
    client.force_login(user)

    response = client.get(reverse(URL))

    assert response.status_code == 200
    assert "00000000-0000-4000-8000-000000000001" in response.content.decode()
