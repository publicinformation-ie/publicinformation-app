from datetime import datetime, timedelta
from datetime import timezone as dt_timezone

from django.utils import timezone

import pytest

from froide.account.factories import UserFactory
from froide.campaign.models import Campaign
from froide.foirequest.models import FoiRequest
from froide.organization.models import (
    Organization,
    OrganizationMembership,
    OrganizationMembershipStatus,
    OrganizationRole,
)
from froide.publicbody.factories import JurisdictionFactory, PublicBodyFactory
from froide.publicbody.models import Category, Classification

from .factories import FoiRequestFactory


@pytest.fixture
def request_data(db):
    berlin = JurisdictionFactory(name="Berlin", rank=1)
    hamburg = JurisdictionFactory(name="Hamburg", rank=2)

    environment = Category.add_root(
        name="Environment", slug="environment", is_topic=True
    )
    water = environment.add_child(name="Water", slug="water", is_topic=True)
    traffic = Category.add_root(name="Traffic", slug="traffic", is_topic=True)

    ministry = Classification.add_root(name="Ministry", slug="ministry")
    agency = ministry.add_child(name="Agency", slug="agency")

    pb_berlin = PublicBodyFactory(
        name="Berlin Body", jurisdiction=berlin, classification=agency
    )
    pb_berlin.categories.add(water)
    pb_hamburg = PublicBodyFactory(
        name="Hamburg Body", jurisdiction=hamburg, classification=ministry
    )
    pb_hamburg.categories.add(traffic)

    user1 = UserFactory(username="user1")
    user2 = UserFactory(username="user2")
    organization = Organization.objects.create(
        name="Org", slug="org", show_in_list=True
    )
    OrganizationMembership.objects.create(
        organization=organization,
        user=user1,
        role=OrganizationRole.MEMBER,
        status=OrganizationMembershipStatus.ACTIVE,
    )
    campaign = Campaign.objects.create(name="Campaign", slug="campaign", public=True)

    req_berlin = FoiRequestFactory(
        title="Alpha request",
        public_body=pb_berlin,
        jurisdiction=berlin,
        user=user1,
        status=FoiRequest.STATUS.RESOLVED,
        resolution=FoiRequest.RESOLUTION.SUCCESSFUL,
        costs=10,
        campaign=campaign,
        created_at=datetime(2024, 1, 10, 12, 0, tzinfo=dt_timezone.utc),
        last_message=datetime(2024, 2, 1, 12, 0, tzinfo=dt_timezone.utc),
        due_date=timezone.now() + timedelta(days=5),
    )
    req_berlin.tags.add("alpha")
    req_hamburg = FoiRequestFactory(
        title="Beta request",
        public_body=pb_hamburg,
        jurisdiction=hamburg,
        user=user2,
        status=FoiRequest.STATUS.AWAITING_RESPONSE,
        resolution="",
        costs=0,
        campaign=None,
        created_at=datetime(2024, 6, 1, 12, 0, tzinfo=dt_timezone.utc),
        last_message=datetime(2024, 7, 1, 12, 0, tzinfo=dt_timezone.utc),
        due_date=timezone.now() - timedelta(days=5),
    )
    req_hamburg.tags.add("beta")

    return {
        "berlin": berlin,
        "hamburg": hamburg,
        "environment": environment,
        "traffic": traffic,
        "ministry": ministry,
        "agency": agency,
        "pb_berlin": pb_berlin,
        "pb_hamburg": pb_hamburg,
        "user1": user1,
        "user2": user2,
        "organization": organization,
        "campaign": campaign,
        "req_berlin": req_berlin,
        "req_hamburg": req_hamburg,
    }
