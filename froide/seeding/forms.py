from django import forms
from django.utils.translation import gettext_lazy as _

from froide.foirequest.models.request import Resolution
from froide.foirequest.validators import validate_postal_content_type
from froide.practice.predicates import practice_body_error
from froide.publicbody.models import PublicBody
from froide.publicbody.widgets import PublicBodySelect
from froide.upload.forms import FileUploaderField
from froide.upload.models import Upload

from .pdf_text import has_extractable_text

ATTESTATION_LABEL = _("I have reviewed these files for third-party personal data.")

NO_TEXT_ERROR = _(
    "“%(name)s” yields no extractable text and would publish as an empty "
    "document page. Remove or replace it — there is no override."
)


class DateInput(forms.DateInput):
    input_type = "date"


class SeededRequestForm(forms.Form):
    """Step 1: the request as it was sent off-platform."""

    title = forms.CharField(
        max_length=255,
        label=_("Request title"),
        help_text=_("Shown as the public title of the request."),
    )
    public_body = forms.ModelChoiceField(
        label=_("Public body"),
        queryset=PublicBody.objects.all(),
        widget=PublicBodySelect,
    )
    request_date = forms.DateField(
        label=_("Date the request was sent"), widget=DateInput
    )
    request_text = forms.CharField(
        label=_("Text of the request"), widget=forms.Textarea(attrs={"rows": 10})
    )

    def clean_public_body(self):
        publicbody = self.cleaned_data["public_body"]
        error = practice_body_error([publicbody])
        if error:
            raise forms.ValidationError(error)
        return publicbody


class SeededResponseForm(forms.Form):
    """Step 2: the response, its files, and the review attestation."""

    response_date = forms.DateField(
        label=_("Date the response was received"), widget=DateInput
    )
    response_text = forms.CharField(
        label=_("Text of the response"), widget=forms.Textarea(attrs={"rows": 10})
    )
    resolution = forms.ChoiceField(label=_("Outcome"), choices=Resolution.choices)
    uploads = FileUploaderField(
        label=_("Response files"),
        required=True,
        allowed_file_types=[".pdf"],
        help_text=_(
            "PDFs only. They publish immediately, so they must already be "
            "redacted, and each must contain selectable text — scans without "
            "an OCR text layer are rejected."
        ),
    )
    reviewed = forms.BooleanField(label=ATTESTATION_LABEL, required=True)

    def __init__(self, *args, user=None, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean_uploads(self):
        upload_urls = self.cleaned_data["uploads"]
        uploads = []
        errors = []
        for upload_url in upload_urls:
            upload = Upload.objects.get_by_url(upload_url, user=self.user)
            if upload is None:
                raise forms.ValidationError(_("Unknown or expired upload."))
            validate_postal_content_type(upload.content_type)
            if not has_extractable_text(
                upload.temporary_file_path, filename=upload.filename
            ):
                errors.append(
                    forms.ValidationError(
                        NO_TEXT_ERROR, params={"name": upload.filename}
                    )
                )
            uploads.append(upload)
        if errors:
            raise forms.ValidationError(errors)
        return uploads
