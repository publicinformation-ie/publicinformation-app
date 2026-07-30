from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils.translation import gettext_lazy as _
from django.views.generic import FormView, ListView

from froide.foirequest.models import FoiRequest

from .forms import SeededRequestForm, SeededResponseForm
from .seeder import create_draft_request, is_seeded_draft, publish_response


class TrustedUserRequiredMixin(LoginRequiredMixin):
    """Anonymous visitors are sent to log in; logged-in strangers get a 403.

    `is_trusted` already exists on the account model and is already unset for
    everyone but the publishing account, so no new permission object is
    needed here.
    """

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and not request.user.is_trusted:
            raise PermissionDenied
        return super().dispatch(request, *args, **kwargs)


class RequestCreateView(TrustedUserRequiredMixin, FormView):
    """Step 1: record the request that was sent off-platform."""

    template_name = "seeding/request_create.html"
    form_class = SeededRequestForm

    def form_valid(self, form):
        foirequest = create_draft_request(
            user=self.request.user,
            public_body=form.cleaned_data["public_body"],
            title=form.cleaned_data["title"],
            request_text=form.cleaned_data["request_text"],
            request_date=form.cleaned_data["request_date"],
        )
        self.success_url = reverse(
            "seeding-upload_response", kwargs={"pk": foirequest.pk}
        )
        return super().form_valid(form)


class MyDraftsView(TrustedUserRequiredMixin, ListView):
    """Unpublished drafts are otherwise invisible: nothing links to a
    non-public request, so a step-1 submission abandoned before step 2 would
    be lost without this list."""

    template_name = "seeding/drafts.html"

    def get_queryset(self):
        candidates = (
            FoiRequest.objects.filter(user=self.request.user, public=False)
            .select_related("public_body")
            .order_by("-created_at")
        )
        # `public=False` alone also matches a trusted user's real embargoed/
        # private requests, not just seeded drafts (see determine_visibility()
        # in froide.foirequest.models.request). Narrow to the same IMPORT-only
        # heuristic is_seeded_draft() uses so this list only ever shows
        # requests this pipeline created.
        return [fr for fr in candidates if is_seeded_draft(fr, self.request.user)]


class ResponseUploadView(TrustedUserRequiredMixin, FormView):
    """Step 2: attach the response and publish."""

    template_name = "seeding/response_upload.html"
    form_class = SeededResponseForm

    def get_foirequest(self):
        foirequest = get_object_or_404(FoiRequest, pk=self.kwargs["pk"])
        if not is_seeded_draft(foirequest, self.request.user):
            raise PermissionDenied
        return foirequest

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["user"] = self.request.user
        return kwargs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["foirequest"] = self.foirequest
        return context

    def get(self, request, *args, **kwargs):
        self.foirequest = self.get_foirequest()
        return super().get(request, *args, **kwargs)

    def post(self, request, *args, **kwargs):
        self.foirequest = self.get_foirequest()
        return super().post(request, *args, **kwargs)

    def form_valid(self, form):
        publish_response(
            foirequest=self.foirequest,
            response_text=form.cleaned_data["response_text"],
            response_date=form.cleaned_data["response_date"],
            resolution=form.cleaned_data["resolution"],
            uploads=form.cleaned_data["uploads"],
        )
        messages.add_message(
            self.request, messages.SUCCESS, _("The request has been published.")
        )
        self.success_url = self.foirequest.get_absolute_url()
        return super().form_valid(form)
