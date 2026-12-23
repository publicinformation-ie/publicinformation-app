"""Helpers for running search-backed views against Postgres."""

from django.db.models import Count


class DatabaseFilterSetMixin:
    """Changes a search FilterSet to apply its filters with the Django ORM.

    Subclasses replace the individual methods whose search-specific query
    objects cannot be used on a QuerySet.
    """

    def apply_filter(self, qs, name, *args, **kwargs):
        return qs.filter(*args, **kwargs)

    def auto_query(self, qs, name, value):
        return qs

    def filter_without(self, queryset, exclude=()):
        """Apply every active filter except those in ``exclude``."""
        for name, value in self.form.cleaned_data.items():
            if name in exclude:
                continue
            queryset = self.filters[name].filter(queryset, value)
        return queryset


def get_database_facets(
    queryset,
    filterset,
    facet_config,
    bucket_fields,
    filter_fields=None,
):
    """Grouped counts in the bucket shape ``SearchManager.get_facets`` reads.

    For each facet, all active filters except the facet's own filter are
    applied to ``queryset``, so its counts still offer the other options of
    the current search.
    """
    filter_fields = filter_fields or {}
    facets = {}
    for key in facet_config:
        config = facet_config[key]
        filter_name = filter_fields.get(key, config.get("query_param", key))
        bucket_field = bucket_fields[key]
        qs = filterset.filter_without(queryset, exclude=(filter_name,))
        qs = qs.exclude(**{"%s__isnull" % bucket_field: True})
        rows = (
            qs.order_by()
            .values(bucket_field)
            .annotate(doc_count=Count("pk", distinct=True))
            .order_by("-doc_count", bucket_field)
        )
        facets[key] = {
            "buckets": [
                {"key": row[bucket_field], "doc_count": row["doc_count"]}
                for row in rows
            ]
        }
    return facets
