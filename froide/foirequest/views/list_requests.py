import re
from urllib.parse import urlencode

from django.http import HttpResponse
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.translation import gettext_lazy as _

from froide.helper.search.views import BaseSearchView
from froide.publicbody.models import Jurisdiction
from froide.search_gateway.highlights import sanitize_highlight
from froide.search_gateway.request_search import (
    apply_request_text_search,
    search_request_ids,
)

from ..documents import FoiRequestDocument
from ..feeds import LatestFoiRequestsFeed, LatestFoiRequestsFeedAtom
from ..filters import (
    FILTER_ORDER,
    SUB_FILTERS,
    FoiRequestDatabaseFilterSet,
    FoiRequestFilterSet,
)
from ..models import FoiRequest
from ..querysets import listable_requests

# Bounded: int() refuses very long digit strings.
NUM_RE = re.compile(r"^\[?\#?(\d{1,18})\]?$")


class BaseListRequestView(BaseSearchView):
    search_name = "foirequest"
    template_name = "foirequest/list.html"
    show_filters = {
        "jurisdiction",
        "status",
        "category",
        "campaign",
        "sort",
        "hide_project_duplicates",
    }
    advanced_filters = {"jurisdiction", "category", "campaign"}
    has_facets = True
    facet_config = {
        "jurisdiction": {
            "model": Jurisdiction,
            "getter": lambda x: x["object"].slug,
            "label_getter": lambda x: x["object"].name,
            "label": _("jurisdictions"),
        }
    }
    search_url_name = "foirequest-list"
    default_sort = "-last_message"
    select_related = ("public_body", "jurisdiction")
    model = FoiRequest
    document = FoiRequestDocument
    filterset = FoiRequestFilterSet

    def get_base_search(self):
        return super().get_base_search().filter("term", public=True)


class ListRequestView(BaseListRequestView):
    feed = None
    search_manager_kwargs = {
        "filter_order": FILTER_ORDER,
        "sub_filters": SUB_FILTERS,
    }
    database_filterset = FoiRequestDatabaseFilterSet
    database_facet_fields = {"jurisdiction": "jurisdiction_id"}

    def get_database_base_queryset(self):
        return listable_requests().order_by("-last_message", "-pk")

    def apply_database_query(self, qs):
        query = self.request.GET.get("q")
        if not query:
            return qs
        result = search_request_ids(query)
        self.database_search_result = result
        self.database_capped = result.capped
        return apply_request_text_search(qs, result)

    def decorate_database_page(self, object_list):
        result = getattr(self, "database_search_result", None)
        if result is not None and result.highlights:
            for obj in object_list:
                highlight = result.highlights.get(obj.pk)
                if highlight:
                    obj.query_highlight = sanitize_highlight(highlight)
        return object_list

    def get_database_unavailable(self):
        if self.feed is not None:
            response = HttpResponse(status=503)
            response["Retry-After"] = "300"
            return response
        return super().get_database_unavailable()

    def get(self, request, *args, **kwargs):
        q = request.GET.get("q", "")
        id_match = NUM_RE.match(q)
        if id_match is not None:
            try:
                req = FoiRequest.objects.get(pk=id_match.group(1))
                return redirect(req.get_absolute_short_url())
            except FoiRequest.DoesNotExist:
                pass
        return super().get(request, *args, **kwargs)

    def show_facets(self):
        return self.has_query

    def render_to_response(self, context, **response_kwargs):
        if self.feed is not None:
            if self.feed == "rss":
                klass = LatestFoiRequestsFeed
            else:
                klass = LatestFoiRequestsFeedAtom
            feed_obj = klass(context["object_list"], data=self.filtered_objs)
            return feed_obj(self.request)

        return super().render_to_response(context, **response_kwargs)


def search(request):
    params = urlencode({"q": request.GET.get("q", "")})
    return redirect(reverse("foirequest-list") + "?" + params)
