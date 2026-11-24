from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import RequestFactory
from django.urls import reverse

import pytest

from froide.foirequest.models import FoiRequest
from froide.proof.forms import handle_proof_form
from froide.proof.models import Proof
from froide.proof.tests import JPEG_BYTES


@pytest.fixture(autouse=True)
def proof_disabled(settings):
    settings.DISABLED_FEATURES = {"proof"}


def proof_files():
    return {
        "proof_image": SimpleUploadedFile(
            "proof.jpg", JPEG_BYTES, content_type="image/jpeg"
        )
    }


@pytest.mark.django_db
def test_handle_proof_form_returns_none_when_disabled(world):
    req = FoiRequest.objects.all()[0]
    request = RequestFactory().post("/", {"proof_name": "My ID", **proof_files()})
    request.user = req.user
    assert handle_proof_form(request) is None
    assert Proof.objects.count() == 0


@pytest.mark.django_db
def test_make_request_ignores_proof_post_when_disabled(world, client):
    from froide.publicbody.models import PublicBody

    assert client.login(email="info@fragdenstaat.de", password="froide")
    pb = PublicBody.objects.filter(jurisdiction__slug="nrw")[0]
    post = {
        "subject": "Proof gate subject",
        "body": "Proof gate body",
        "publicbody": pb.pk,
        "public": False,
        "proof_name": "My ID",
        **proof_files(),
    }
    response = client.post(reverse("foirequest-make_request"), post)
    assert response.status_code == 302
    assert FoiRequest.objects.filter(title="Proof gate subject").exists()
    assert Proof.objects.count() == 0
    response = client.get(reverse("foirequest-make_request"))
    assert "proof_config" not in response.context


@pytest.mark.django_db
def test_settings_page_has_no_proof_card(world, client):
    req = FoiRequest.objects.all()[0]
    client.force_login(req.user)
    response = client.get(reverse("account-settings"))
    assert response.status_code == 200
    assert 'id="proofs"' not in response.content.decode()


@pytest.mark.django_db
def test_send_message_has_no_proof_section(world, client):
    req = FoiRequest.objects.all()[0]
    client.force_login(req.user)
    response = client.get(req.get_absolute_url())
    assert response.status_code == 200
    assert "Include proofs and other attachments" not in response.content.decode()
