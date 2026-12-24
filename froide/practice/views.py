from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import Http404
from django.shortcuts import render
from django.utils.translation import gettext as _

from froide.foirequest.views.make_request import MakeRequestView
from froide.helper.utils import is_fetch

from .cap import practice_cap_reached, practice_requests_used
from .constants import PRACTICE_REQUEST_LIMIT
from .predicates import get_practice_body


class PracticeRequestView(LoginRequiredMixin, MakeRequestView):
    """The /practice/ entry point.

    A MakeRequestView subclass, so the request goes through Froide's own
    CreateRequestService and send_foi_mail() - the point of the practice
    body is that it exercises the real pipeline, not a mock of it.

    Three things are pinned that the upstream view leaves to the user:
    the recipient, the visibility, and the per-account cap.
    """

    template_name = "foirequest/request.html"

    def dispatch(self, request, *args, **kwargs):
        # LoginRequiredMixin.dispatch handles the anonymous redirect first.
        response = self._reject_if_capped(request)
        if response is not None:
            return response
        return super().dispatch(request, *args, **kwargs)

    def _reject_if_capped(self, request):
        """Enforced on every verb, not just GET.

        The upstream view is csrf_exempt and its POST path builds the
        request from POST vars alone, so a GET-only check would be
        trivially bypassable by posting directly to this URL.
        """
        if not request.user.is_authenticated:
            return None
        if not practice_cap_reached(request.user):
            return None
        if request.method == "POST" and is_fetch(request):
            return self._fetch_error(
                _("You have already sent {limit} practice requests.").format(
                    limit=PRACTICE_REQUEST_LIMIT
                )
            )
        return render(
            request,
            "practice/cap_reached.html",
            {
                "used": practice_requests_used(request.user),
                "limit": PRACTICE_REQUEST_LIMIT,
            },
        )

    def handle_no_permission(self):
        # A redirect to the login page looks like success to the request
        # page's script, which would then discard the user's text.
        if self.request.method == "POST" and is_fetch(self.request):
            return self._fetch_error(
                _(
                    "You are no longer logged in. Please log in in another tab, "
                    "then reload this page and submit again."
                )
            )
        return super().handle_no_permission()

    def _fetch_error(self, message):
        """The request page's script reads a 400 as JSON form errors."""
        request_form = self.get_form()
        request_form.add_error(None, message)
        return self.form_error_response(
            request_form=request_form,
            publicbody_form=self.get_publicbody_form(),
            user_form=None,
            proof_form=None,
        )

    def get_publicbodies(self):
        """Always the practice body, on GET and POST alike.

        Overriding the whole method (rather than
        get_publicbodies_from_context) is deliberate: the upstream
        implementation clears the cached list on POST so bodies come from
        POST vars. Returning a non-empty list here makes
        get_publicbody_form() return a FakePublicBodyForm, so no
        user-supplied publicbody field is ever read.
        """
        body = get_practice_body()
        if body is None:
            raise Http404("The practice body has not been seeded.")
        return [body]

    def check_publicbodies(self, publicbodies):
        return None

    def get_initial(self):
        initial = super().get_initial()
        initial["public"] = False
        initial["hide_public"] = True
        initial["hide_publicbody"] = True
        initial["hide_similar"] = True
        return initial

    def get_config(self, form):
        config = super().get_config(form)
        # The base view reads these from the query string or the posted
        # form, so get_initial() alone does not hide anything. Drafts are
        # not offered: they are sent through the ordinary request view,
        # which does not accept the practice body.
        for key in ("hide_draft", "hide_public", "hide_publicbody", "hide_similar"):
            config[key] = True
        return config

    def form_valid(self, request_form=None, **kwargs):
        # The hidden widget from get_initial() is cosmetics; this is the
        # enforcement. FoiRequest.determine_visibility() turns public=False
        # into VISIBILITY.VISIBLE_TO_REQUESTER, which is the whole of the
        # "requester only" requirement.
        request_form.cleaned_data["public"] = False
        return super().form_valid(request_form=request_form, **kwargs)

    def get_context_data(self, **kwargs):
        kwargs["is_practice"] = True
        kwargs["practice_requests_used"] = practice_requests_used(self.request.user)
        kwargs["practice_request_limit"] = PRACTICE_REQUEST_LIMIT
        return super().get_context_data(**kwargs)
