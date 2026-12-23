"""Postgres querysets for the public body directory and search API."""

from django.db.models import Case, IntegerField, Q, Value, When

# Each word adds two unindexed substring conditions, so the input is bounded.
MAX_NAME_QUERY_LENGTH = 200


def filter_public_bodies_by_name(queryset, query):
    """Match every query word in the name or alternative names.

    Matching ignores case and accents (Postgres ``unaccent``). Names that
    start with the query are ordered first, then by name.
    """
    words = query[:MAX_NAME_QUERY_LENGTH].split()
    if not words:
        return queryset.order_by("name", "pk")
    distinct_words = {word.lower(): word for word in words}.values()
    for word in distinct_words:
        queryset = queryset.filter(
            Q(name__unaccent__icontains=word) | Q(other_names__unaccent__icontains=word)
        )
    normalised = " ".join(words)
    return queryset.alias(
        prefix_rank=Case(
            When(name__unaccent__istartswith=normalised, then=Value(0)),
            default=Value(1),
            output_field=IntegerField(),
        )
    ).order_by("prefix_rank", "name", "pk")
