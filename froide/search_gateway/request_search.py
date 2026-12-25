"""Text search for FOI requests: gateway finds ranked ids, Postgres decides."""

from django.db.models import Case, IntegerField, When

from .client import SearchGatewayClient


def search_request_ids(query):
    return SearchGatewayClient().search(query)


def apply_request_text_search(queryset, result):
    """Restrict ``queryset`` to the gateway matches, in relevance order."""
    if not result.ids:
        return queryset.none()
    ordering = Case(
        *[When(pk=pk, then=position) for position, pk in enumerate(result.ids)],
        output_field=IntegerField(),
    )
    return queryset.filter(pk__in=result.ids).order_by(ordering)
