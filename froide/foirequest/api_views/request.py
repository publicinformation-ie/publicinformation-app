from django.conf import settings
from django.contrib.auth import get_user_model
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from django_filters import rest_framework as filters
from rest_framework import mixins, permissions, status, throttling, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from taggit.models import Tag

from froide.campaign.models import Campaign
from froide.foirequest.permissions import WriteFoiRequestPermission
from froide.helper.search.api_views import ESQueryMixin
from froide.search_gateway.client import SearchGatewayUnavailable
from froide.search_gateway.request_search import (
    apply_request_text_search,
    search_request_ids,
)

from ..auth import (
    CreateOnlyWithScopePermission,
    FoiRequestScope,
    get_read_foirequest_queryset,
    get_write_foirequest_queryset,
    throttle_action,
)
from ..documents import FoiRequestDocument
from ..filters import FoiRequestDatabaseFilterSet, FoiRequestFilterSet
from ..models import FoiRequest
from ..querysets import listable_requests
from ..serializers import (
    FoiRequestDetailSerializer,
    FoiRequestListSerializer,
    MakeRequestSerializer,
)
from ..utils import check_throttle

User = get_user_model()


def filter_by_user_queryset(request):
    user_filter = Q(is_active=True, private=False)
    if request is None or not request.user.is_authenticated:
        return User.objects.filter(user_filter)

    user = request.user
    token = request.auth

    if not token and user.is_superuser:
        return User.objects.all()

    # Either not OAuth or OAuth and valid token
    if not token or token.is_valid([FoiRequestScope.READ_REQUEST]):
        # allow filter by own user
        user_filter |= Q(pk=request.user.pk)

    return User.objects.filter(user_filter)


def filter_by_authenticated_user_queryset(request):
    if request is None or not request.user.is_authenticated:
        return User.objects.none()

    user = request.user
    token = request.auth

    if not token and user.is_superuser:
        # Allow superusers complete access
        return User.objects.all()

    if not token or token.is_valid([FoiRequestScope.READ_REQUEST]):
        # allow filter by own user
        return User.objects.filter(id=user.id)
    return User.objects.none()


INTERNAL_TAG_PREFIX = FoiRequest.tags.INTERNAL_PREFIX


def is_internal_tag(name):
    return name.startswith(INTERNAL_TAG_PREFIX)


class FoiRequestFilter(filters.FilterSet):
    user = filters.ModelChoiceFilter(queryset=filter_by_user_queryset)
    tags = filters.CharFilter(method="tag_filter")
    categories = filters.CharFilter(method="categories_filter")
    classification = filters.CharFilter(method="classification_filter")
    reference = filters.CharFilter(method="reference_filter")
    follower = filters.ModelChoiceFilter(
        queryset=filter_by_authenticated_user_queryset, method="follower_filter"
    )
    costs = filters.RangeFilter()
    campaign = filters.ModelChoiceFilter(
        queryset=Campaign.objects.filter(public=True),
        null_value="-",
        null_label=_("no campaign"),
        lookup_expr="isnull",
        method="campaign_filter",
    )
    created_at_after = filters.DateFilter(field_name="created_at", lookup_expr="gte")
    created_at_before = filters.DateFilter(field_name="created_at", lookup_expr="lt")
    has_same = filters.BooleanFilter(
        field_name="same_as", lookup_expr="isnull", exclude=True
    )

    # FIXME: default ordering should be undetermined?
    # ordering = filters.OrderingFilter(
    #     fields=(
    #         ('last_message', 'last_message'),
    #         ('first_message', 'first_message')
    #     ),
    #     field_labels={
    #         '-last_message': 'By last message (latest first)',
    #         '-first_message': 'By first message (latest first)',
    #         'last_message': 'By last message (oldest first)',
    #         'first_message': 'By first message (oldest first)',
    #     }
    # )

    class Meta:
        model = FoiRequest
        fields = (
            "user",
            "is_foi",
            "checked",
            "jurisdiction",
            "tags",
            "resolution",
            "status",
            "reference",
            "classification",
            "public_body",
            "slug",
            "costs",
            "project",
            "campaign",
            "law",
        )

    def tag_filter(self, queryset, name, value):
        if is_internal_tag(value) and not self.request.user.is_staff:
            return queryset.none()
        return queryset.filter(
            **{
                "tags__name": value,
            }
        )

    def categories_filter(self, queryset, name, value):
        return queryset.filter(
            **{
                "public_body__categories__name": value,
            }
        )

    def classification_filter(self, queryset, name, value):
        return queryset.filter(
            **{
                "public_body__classification__name": value,
            }
        )

    def reference_filter(self, queryset, name, value):
        return queryset.filter(
            **{
                "reference__startswith": value,
            }
        )

    def follower_filter(self, queryset, name, value):
        return queryset.filter(followers__user=value)

    def campaign_filter(self, queryset, name, value):
        if value == "-":
            return queryset.filter(campaign__isnull=True)
        return queryset.filter(campaign=value)


class MakeRequestThrottle(throttling.BaseThrottle):
    def allow_request(self, request, view):
        return not bool(check_throttle(request.user, FoiRequest))


class FoiRequestViewSet(
    mixins.CreateModelMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    ESQueryMixin,
    viewsets.GenericViewSet,
):
    serializer_action_classes = {
        "create": MakeRequestSerializer,
        "list": FoiRequestListSerializer,
        "update": FoiRequestListSerializer,
        "retrieve": FoiRequestDetailSerializer,
    }
    filter_backends = (filters.DjangoFilterBackend,)
    filterset_class = FoiRequestFilter
    permission_classes = (CreateOnlyWithScopePermission, WriteFoiRequestPermission)
    required_scopes = [FoiRequestScope.MAKE_REQUEST]
    search_model = FoiRequest
    search_document = FoiRequestDocument
    read_token_scopes = [FoiRequestScope.READ_REQUEST]
    searchfilterset_class = FoiRequestFilterSet

    def get_serializer_class(self):
        try:
            return self.serializer_action_classes[self.action]
        except (KeyError, AttributeError):
            return FoiRequestListSerializer

    def get_queryset(self):
        if self.request.method in permissions.SAFE_METHODS:
            qs = get_read_foirequest_queryset(self.request)
        else:
            qs = get_write_foirequest_queryset(self.request)
        return self.optimize_query(qs)

    def optimize_query(self, qs):
        extras = ()
        if self.action == "retrieve":
            extras = ("law",)
        qs = qs.prefetch_related(
            "public_body", "user", "tags", "public_body__jurisdiction", *extras
        )
        return qs

    @action(detail=False, methods=["get"])
    def search(self, request):
        if not settings.FROIDE_SEARCH_ENABLED:
            return self.database_search_view(request)
        return self.search_view(request)

    def database_search_view(self, request):
        """List or search public requests from Postgres when no search engine is configured."""
        qs = listable_requests().order_by("-last_message", "-pk")
        query = request.GET.get("q")
        if query:
            try:
                result = search_request_ids(query)
            except SearchGatewayUnavailable:
                return Response(
                    {"detail": _("Search is unavailable")},
                    status=status.HTTP_503_SERVICE_UNAVAILABLE,
                    headers={"Retry-After": "300"},
                )
            qs = apply_request_text_search(qs, result)
        filterset = FoiRequestDatabaseFilterSet(
            request.GET,
            queryset=qs,
        )
        if not filterset.is_valid():
            raise ValidationError(filterset.errors)
        qs = filterset.qs
        page = self.paginate_queryset(self.optimize_query(qs))
        serializer = self.get_serializer(page, many=True)
        return self.get_paginated_response(serializer.data)

    @action(
        detail=False,
        methods=["get"],
        url_path="tags/autocomplete",
        url_name="tags-autocomplete",
    )
    def tags_autocomplete(self, request):
        query = request.GET.get("q", "")
        tags = Tag.objects.none()
        if query:
            tags = (
                Tag.objects.filter(name__istartswith=query)
                .only("name")
                .order_by("name")
            )
            # The admin uses this endpoint too, so staff still see internal tags
            if not request.user.is_staff:
                tags = tags.exclude(name__startswith=INTERNAL_TAG_PREFIX)

        page = self.paginate_queryset(tags)
        return self.get_paginated_response(
            [{"value": t.name, "label": t.name} for t in page]
        )

    @throttle_action((MakeRequestThrottle,))
    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        instance = self.perform_create(serializer)
        data = {"status": "success", "url": instance.get_absolute_domain_url()}
        headers = {"Location": str(instance.get_absolute_url())}
        return Response(data, status=status.HTTP_201_CREATED, headers=headers)

    def perform_create(self, serializer):
        return serializer.save(user=self.request.user, request=self.request)
