from django import forms
from django.utils.translation import gettext_lazy as _

from froide.helper.spam import SpamProtectionMixin
from froide.helper.widgets import BootstrapRadioSelect

from .models import EXTERNAL_PROBLEM_CHOICES, USER_PROBLEM_CHOICES, ProblemReport


class ProblemReportForm(forms.Form):
    kind = forms.ChoiceField(
        choices=[],
        label=_("What is the problem?"),
        widget=BootstrapRadioSelect,
    )
    description = forms.CharField(
        required=False,
        label=_("Details"),
        widget=forms.Textarea(attrs={"class": "form-control", "rows": "2"}),
    )

    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop("user", None)
        self.message = kwargs.pop("message", None)
        is_requester = self.user.id == self.message.request.user_id
        kwargs["prefix"] = "problemreport_{}_".format(self.message.pk)
        super().__init__(*args, **kwargs)
        if is_requester:
            self.fields["kind"].choices = USER_PROBLEM_CHOICES
        else:
            self.fields["kind"].choices = EXTERNAL_PROBLEM_CHOICES

    def save(self):
        description = self.cleaned_data["description"]
        report = ProblemReport.objects.report(
            message=self.message,
            kind=self.cleaned_data["kind"],
            user=self.user,
            description=description,
        )
        return report


class RedactionRequestForm(SpamProtectionMixin, forms.Form):
    SPAM_PROTECTION = {
        "timing": True,
        "captcha": "ip",
        "action": "redaction_request",
        "action_limit": 3,
        "action_block": True,
    }

    email = forms.EmailField(
        label=_("Your email address"),
        help_text=_("So a moderator can follow up with you about this request."),
        widget=forms.EmailInput(attrs={"class": "form-control"}),
    )
    description = forms.CharField(
        label=_("What needs to be redacted, and why?"),
        widget=forms.Textarea(attrs={"class": "form-control", "rows": "4"}),
    )

    def __init__(self, *args, **kwargs):
        self.message = kwargs.pop("message")
        super().__init__(*args, **kwargs)

    def save(self):
        return ProblemReport.objects.report(
            message=self.message,
            kind=ProblemReport.PROBLEM.REDACTION_NEEDED,
            reporter_email=self.cleaned_data["email"],
            description=self.cleaned_data["description"],
        )
