from datetime import date

from django.http import QueryDict
from django.urls import reverse

from froide.seeding.forms import SeededRequestForm, SeededResponseForm
from froide.seeding.tests.pdfs import PDF_WITH_TEXT, PDF_WITHOUT_TEXT


def upload_url(upload):
    return reverse("api:upload-detail", kwargs={"guid": str(upload.guid)})


def as_querydict(data):
    qd = QueryDict(mutable=True)
    for key, value in data.items():
        if isinstance(value, list):
            qd.setlist(key, value)
        else:
            qd[key] = value
    return qd


def test_request_form_requires_every_field(seed_world):
    form = SeededRequestForm(data=as_querydict({}))
    assert form.is_valid() is False
    assert set(form.errors) == {"title", "public_body", "request_date", "request_text"}


def test_request_form_accepts_a_public_body_pk(seed_world):
    form = SeededRequestForm(
        data=as_querydict(
            {
                "title": "Records about waiting lists",
                "public_body": str(seed_world["body"].pk),
                "request_date": "2026-01-10",
                "request_text": "I request...",
            }
        )
    )
    assert form.is_valid() is True, form.errors
    assert form.cleaned_data["public_body"] == seed_world["body"]
    assert form.cleaned_data["request_date"] == date(2026, 1, 10)


def response_data(**overrides):
    data = {
        "response_date": "2026-02-04",
        "response_text": "Please find attached.",
        "resolution": "successful",
        "reviewed": "on",
    }
    data.update(overrides)
    return data


def test_response_form_rejects_an_unticked_attestation(trusted_user, make_upload):
    upload = make_upload(trusted_user, "good.pdf", PDF_WITH_TEXT)
    data = response_data()
    del data["reviewed"]
    data["uploads"] = [upload_url(upload)]

    form = SeededResponseForm(data=as_querydict(data), user=trusted_user)

    assert form.is_valid() is False
    assert "reviewed" in form.errors


def test_response_form_names_the_pdf_with_no_extractable_text(
    trusted_user, make_upload
):
    good = make_upload(trusted_user, "good.pdf", PDF_WITH_TEXT)
    bad = make_upload(trusted_user, "scanned.pdf", PDF_WITHOUT_TEXT)
    data = response_data()
    data["uploads"] = [upload_url(good), upload_url(bad)]

    form = SeededResponseForm(data=as_querydict(data), user=trusted_user)

    assert form.is_valid() is False
    errors = " ".join(form.errors["uploads"])
    assert "scanned.pdf" in errors
    assert "good.pdf" not in errors


def test_response_form_accepts_a_text_bearing_pdf(trusted_user, make_upload):
    upload = make_upload(trusted_user, "good.pdf", PDF_WITH_TEXT)
    data = response_data()
    data["uploads"] = [upload_url(upload)]

    form = SeededResponseForm(data=as_querydict(data), user=trusted_user)

    assert form.is_valid() is True, form.errors
    assert [u.pk for u in form.cleaned_data["uploads"]] == [upload.pk]


def test_response_form_rejects_an_upload_belonging_to_another_user(
    trusted_user, seed_world, make_upload
):
    upload = make_upload(seed_world["user"], "other.pdf", PDF_WITH_TEXT)
    data = response_data()
    data["uploads"] = [upload_url(upload)]

    form = SeededResponseForm(data=as_querydict(data), user=trusted_user)

    assert form.is_valid() is False
    assert "uploads" in form.errors
