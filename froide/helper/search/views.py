from django.conf import settings
from django.http import Http404
from django.urls import reverse
from django.utils.functional import cached_property
from django.views.generic import ListView

from .database import get_database_facets
from .facets import SearchManager
from .filters import BaseSearchFilterSet
from .paginator import DatabasePaginator, ElasticsearchPaginator
from .queryset import SearchQuerySetWrapper


class BaseSearchView(ListView):
    allow_empty = True
    search_name = None
    template_name = "helper/search/search_base.html"
    paginate_by = 25
    paginator_class = ElasticsearchPaginator
    show_filters = {}
    advanced_filters = {}
    has_facets = False
    facet_config = {}
    model = None
    document = None
    filterset = BaseSearchFilterSet
    default_sort = "_score"
    filtered_objs = None
    select_related = ()
    prefetch_related = ()
    search_url_name = ""
    search_manager_kwargs = {}
    object_template = None
    # False for subclasses that build their list from the database
    uses_search_engine = True
    # Set to use Postgres when FROIDE_SEARCH_ENABLED is False. The default
    # (None) keeps the "search is unavailable" notice.
    database_filterset = None
    # Facet key -> ORM field (or relation) to group counts by.
    database_facet_fields = {}
    # Set by a database-backed view when only the first N gateway matches
    # were read, so the displayed total is marked incomplete.
    database_capped = False
    using_database = False

    def get(self, request, *args, **kwargs):
        if self.uses_search_engine and not settings.FROIDE_SEARCH_ENABLED:
            if self.database_filterset is None:
                return self.get_without_search()
            self.using_database = True
        else:
            self.using_database = False
        try:
            return super().get(request, *args, **kwargs)
        except Exception as exc:
            from froide.search_gateway.client import SearchGatewayUnavailable

            if self.using_database and isinstance(exc, SearchGatewayUnavailable):
                return self.get_database_unavailable()
            raise

    def get_database_unavailable(self):
        """A page whose text query could not be answered by the gateway."""
        self.object_list = []
        self.filtered_objs = {}
        return self.render_to_response(
            {
                "view": self,
                "object_list": [],
                "search_unavailable": True,
                "search_browse_url": reverse(self.search_url_name)
                if self.search_url_name
                else "",
            }
        )

    def get_without_search(self):
        """Render a "search is unavailable" notice (feeds come out empty)."""
        self.object_list = []
        self.filtered_objs = {}
        return self.render_to_response(
            {"view": self, "object_list": [], "search_unavailable": True}
        )

    def get_search_manager(self):
        get_data = dict(self.request.GET.items())
        get_data.pop(self.page_kwarg, None)
        return SearchManager(
            self.facet_config,
            self.kwargs,
            get_data,
            search_url_name=self.search_url_name,
            **self.search_manager_kwargs,
        )

    def get_base_search(self):
        return self.document.search()

    def get_filterset(self, *args, **kwargs):
        if self.filterset:
            return self.filterset(
                *args, **kwargs, view=self, facet_config=self.facet_config
            )
        return None

    @cached_property
    def has_advanced_filters(self):
        return bool(set(self.filtered_objs) & self.advanced_filters)

    def get_search(self):
        self.search_manager = self.get_search_manager()

        s = self.get_base_search()
        self.has_query = self.request.GET.get("q")
        if not self.has_query:
            s = s.sort(self.default_sort)
        else:
            # Retrieve 10 fragments of highlighted text, to be reduced to 5 later on
            # due to possible duplicates.
            s = s.highlight_options(encoder="html", number_of_fragments=10).highlight(
                "content"
            )
            s = s.sort("_score")
        return s

    def get_paginator(
        self, queryset, per_page, orphans=0, allow_empty_first_page=True, **kwargs
    ):
        if self.using_database:
            return DatabasePaginator(
                queryset,
                per_page,
                orphans=orphans,
                allow_empty_first_page=allow_empty_first_page,
            )
        return super().get_paginator(
            queryset,
            per_page,
            orphans=orphans,
            allow_empty_first_page=allow_empty_first_page,
            **kwargs,
        )

    def get_database_base_queryset(self):
        """Queryset for database mode; required when a view sets a database filterset."""
        raise NotImplementedError

    def get_database_queryset(self):
        self.search_manager = self.get_search_manager()
        self.has_query = self.request.GET.get("q")
        base_qs = self.get_database_base_queryset()
        self.database_base_queryset = base_qs
        qs = self.apply_database_query(base_qs)
        self.database_queryset_base = qs

        filtered = self.get_database_filterset(
            self.search_manager.filter_data,
            queryset=qs,
        )
        self.form = None
        self.database_filterset_obj = None
        self.filtered_objs = {}
        if filtered is not None:
            self.form = filtered.form
            if not self.form.is_valid():
                raise Http404
            data_clean_only = {
                k: v
                for k, v in self.search_manager.filter_data.items()
                if k in self.form.cleaned_data
            }
            for _n, field in filtered.form.fields.items():
                field.widget.data = data_clean_only
            self.database_filterset_obj = filtered
            qs = filtered.qs
            filtered_objs = filtered.form.cleaned_data
            self.filtered_objs = {k: v for k, v in filtered_objs.items() if v}

        if self.select_related:
            qs = qs.select_related(*self.select_related)
        if self.prefetch_related:
            qs = qs.prefetch_related(*self.prefetch_related)
        return qs

    def apply_database_query(self, qs):
        """Hook for narrowing a database queryset to text-search matches."""
        return qs

    def get_database_filterset(self, *args, **kwargs):
        return self.database_filterset(
            *args, **kwargs, view=self, facet_config=self.facet_config
        )

    def get_database_facets(self, queryset):
        if not self.show_facets() or not self.facet_config:
            return {}
        if not queryset.exists():
            return {k: {"buckets": []} for k in self.facet_config}
        facet_data = get_database_facets(
            self.database_queryset_base,
            self.database_filterset_obj,
            self.facet_config,
            self.database_facet_fields,
        )
        return self.search_manager.get_facets(facet_data)

    def get_queryset(self):
        if self.using_database:
            return self.get_database_queryset()
        s = self.get_search()
        sqs = SearchQuerySetWrapper(s, self.model)

        filtered = self.get_filterset(
            self.search_manager.filter_data,
            queryset=sqs,
        )
        self.form = None
        if filtered is not None:
            self.form = filtered.form
            if not self.form.is_valid():
                raise Http404

            # Set only valid data on widgets so they can render filter links
            data_clean_only = {
                k: v
                for k, v in self.search_manager.filter_data.items()
                if k in self.form.cleaned_data
            }
            for _n, field in filtered.form.fields.items():
                field.widget.data = data_clean_only

            sqs = filtered.qs

            filtered_objs = filtered.form.cleaned_data
            self.filtered_objs = {k: v for k, v in filtered_objs.items() if v}

        sqs = self.add_facets(sqs)

        return sqs

    def show_facets(self):
        return self.has_facets

    def add_facets(self, sqs):
        if self.show_facets():
            sqs = sqs.add_aggregation(list(self.facet_config.keys()))
        return sqs

    def paginate_queryset(self, qs, page_size):
        if self.using_database:
            return self.paginate_database_queryset(qs, page_size)
        return self.paginate_search_queryset(qs, page_size)

    def paginate_database_queryset(self, qs, page_size):
        paginator, page, object_list, is_paginated = super().paginate_queryset(
            qs, page_size
        )
        paginator.capped = self.database_capped
        self.count = paginator.count
        self.facets = self.get_database_facets(object_list)
        object_list = self.decorate_database_page(object_list)
        return (paginator, page, object_list, is_paginated)

    def decorate_database_page(self, object_list):
        """Hook to add per-object display data after pagination."""
        return object_list

    def paginate_search_queryset(self, sqs, page_size):
        """
        Paginate with SearchQuerySet, but return queryset
        """
        paginator, page, sqs, is_paginated = super().paginate_queryset(sqs, page_size)

        self.count = sqs.count()
        qs = sqs.to_queryset()
        if self.select_related:
            qs = qs.select_related(*self.select_related)
        if self.prefetch_related:
            qs = qs.prefetch_related(*self.prefetch_related)

        queryset = sqs.wrap_queryset(qs)

        if queryset:
            self.facets = self.search_manager.get_facets(sqs.get_facet_data())
        else:
            # Empty facets
            self.facets = {k: {"buckets": []} for k in self.facet_config}

        return (paginator, page, queryset, is_paginated)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        context.update(
            {
                "count": self.count,
                "form": self.form,
                "facets": self.facets,
                "search_name": self.search_name,
                "search_url": reverse(self.search_url_name),
                "facet_config": self.facet_config,
                "has_facets": any(bool(self.facets[x]["buckets"]) for x in self.facets),
                "has_query": self.has_query,
                "object_template": self.object_template,
                "show_filters": self.show_filters,
                "is_filtered": bool(set(self.search_manager.filter_data) - {"q"}),
                "getvars": self.search_manager.get_pagination_vars(),
                "filtered_objects": self.filtered_objs,
            }
        )
        return context
