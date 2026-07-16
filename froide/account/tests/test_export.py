import json
import zipfile

from django.core.files.storage import default_storage

import pytest

from froide.account.export import create_export, get_export_access_token, get_path
from froide.account.factories import UserFactory
from froide.foirequest.tests.factories import FoiMessageFactory, FoiRequestFactory


@pytest.mark.django_db
def test_export_includes_foirequest_data():
    user = UserFactory.create()
    foirequest = FoiRequestFactory.create(user=user, title="My GDPR Test Request")
    FoiMessageFactory.create(request=foirequest, is_response=False)

    create_export(user)

    access_token = get_export_access_token(user)
    assert access_token

    with default_storage.open(get_path(access_token.token)) as fileobj:
        with zipfile.ZipFile(fileobj) as zf:
            names = zf.namelist()
            request_json_name = "export/requests/%s/request.json" % foirequest.id
            assert request_json_name in names

            data = json.loads(zf.read(request_json_name))
            assert data["title"] == "My GDPR Test Request"
