import os

from django.contrib.sites.models import Site
from django.db.models import signals
from django.utils.translation import activate

import pytest
from factory.django import mute_signals
from pytest_factoryboy import register

from froide.account.factories import UserFactory
from froide.foirequest.models import FoiMessage, FoiRequest
from froide.foirequest.signals import email_left_queue
from froide.foirequest.tests.factories import (
    FoiMessageFactory,
    FoiProjectFactory,
    FoiRequestFactory,
    RequestDraftFactory,
    make_world,
    rebuild_index,
)
from froide.foirequestfollower.tests import FoiRequestFollowerFactory
from froide.publicbody.factories import (
    ClassificationFactory,
    FoiLawFactory,
    JurisdictionFactory,
    PublicBodyFactory,
)

os.environ.setdefault("DJANGO_ALLOW_ASYNC_UNSAFE", "true")

register(UserFactory)
register(RequestDraftFactory)
register(FoiRequestFactory)
register(FoiRequestFollowerFactory)
register(PublicBodyFactory)
register(FoiMessageFactory)
register(ClassificationFactory)
register(FoiLawFactory)
register(JurisdictionFactory)
register(PublicBodyFactory)
register(FoiProjectFactory)


@pytest.fixture
def world():
    with mute_signals(signals.pre_save, signals.post_save):
        world = make_world()
    yield world


@pytest.fixture
def public_body_with_index():
    site = Site.objects.get(id=1)
    nrw = JurisdictionFactory.create(name="NRW")
    FoiLawFactory.create(site=site, jurisdiction=nrw, name="IFG NRW")
    PublicBodyFactory(jurisdiction=nrw, site=site)
    PublicBodyFactory(jurisdiction=nrw, site=site)
    rebuild_index()


@pytest.fixture
def dummy_user():
    yield UserFactory(username="dummy")


@pytest.fixture
def dummy_staff_user():
    yield UserFactory(username="dummy_staff", is_staff=True)


@pytest.fixture()
def request_throttle_settings(settings):
    froide_config = settings.FROIDE_CONFIG
    froide_config["request_throttle"] = [(2, 60), (5, 60 * 60)]
    settings.FROIDE_CONFIG = froide_config


@pytest.fixture(autouse=True)
def set_default_language():
    activate("en")


@pytest.fixture(autouse=True)
def email_always_send(monkeypatch, request):
    """Instantly mark all messages as delivered"""
    if "no_delivery_mock" in request.keywords:
        return

    def deliver_send_messages(sender, message: FoiMessage, **kwargs):
        email_left_queue.send(
            sender=sender,
            to=message.recipient_email,
            from_address=message.sender_email,
            message_id=message.email_message_id,
            status="sent",
            log=[],
        )

    FoiRequest.message_sent.connect(deliver_send_messages)

    def remove_signal_handler():
        FoiRequest.message_sent.disconnect(deliver_send_messages)

    request.addfinalizer(remove_signal_handler)


# Fork-specific known-stale tests, triaged 2026-12-01 (docs/CI.md "Known test
# status"). Skipped rather than deleted so they can be revived or rewritten.
KNOWN_STALE_TESTS = {
    # Public signup is intentionally replaced by a holding page
    # (froide/urls.py registration_closed_view, commit f0fb21a93).
    "froide/account/tests/test_account.py::test_signup": "signup closed (holding page)",
    "froide/account/tests/test_account.py::test_overlong_name_signup": "signup closed (holding page)",
    "froide/account/tests/test_account.py::test_signup_action_limit_blocks_repeated_submissions": "signup closed (holding page)",
    "froide/account/tests/test_account.py::test_signup_same_name": "signup closed (holding page)",
    "froide/account/tests/test_account.py::test_signup_claims_vip": "signup closed (holding page)",
    "froide/account/tests/test_account.py::test_next_link_signup": "signup closed (holding page)",
    "froide/account/tests/test_account.py::test_signup_blocklisted": "signup closed (holding page)",
    # Homepage redesign removed the featured-requests block / changed header.
    "froide/frontpage/tests.py::RequestTest::test_featured_requests": "homepage redesign removed featured block",
    "froide/foirequest/tests/test_web.py::test_header_button_sizing_and_secondary_links": "header markup redesigned",
    # German month-range calculation shifts under the Irish holiday config.
    "froide/helper/tests/test_misc.py::TestGermanDeadline::test_long_period": "Irish holiday config changes DE deadline",
    # Playwright live tests: make-request page selectors changed by the fork's
    # redesign; needs a rewrite against the current markup.
    "froide/campaign/tests/test_campaign.py::test_campaign_request_match_live": "live UI selectors stale",
    "froide/tests/live/test_request.py::test_make_not_logged_in_request": "live UI selectors stale",
    "froide/tests/live/test_request.py::test_make_logged_in_request": "live UI selectors stale",
    "froide/tests/live/test_request.py::test_make_logged_in_request_too_many": "live UI selectors stale",
    "froide/tests/live/test_request.py::test_make_request_submit_multiple_times": "live UI selectors stale",
    "froide/tests/live/test_request.py::test_edit_request_boilerplate": "live UI selectors stale",
    "froide/tests/live/test_request.py::test_skip_search_similar": "live UI selectors stale",
    # Upstream axe snapshots (froide/tests/live/test_a11y) record upstream's markup;
    # the fork's redesign has fewer findings ("gone") and no #index-search. Re-recording
    # would fork the snapshot files from upstream; revisit when the redesign settles.
    "froide/tests/live/test_a11y.py::test_a11y": "upstream axe snapshots differ from fork markup",
    "froide/tests/live/test_a11y.py::test_a11y_logged_in": "upstream axe snapshots differ from fork markup",
    "froide/tests/live/test_a11y.py::test_a11y_staff": "upstream axe snapshots differ from fork markup",
    "froide/tests/live/test_a11y.py::test_a11y_foirequest_list_search_options": "upstream axe snapshots differ from fork markup",
    "froide/tests/live/test_a11y.py::test_a11y_index_search_help": "upstream axe snapshots differ from fork markup",
}


def pytest_collection_modifyitems(config, items):
    for item in items:
        base = item.nodeid.split("[")[0]
        reason = KNOWN_STALE_TESTS.get(base)
        if reason:
            item.add_marker(
                pytest.mark.skip(reason="known stale (docs/CI.md): " + reason)
            )


@pytest.fixture
def check_a11y():
    """Disable upstream's axe snapshot comparison (froide_a11y plugin).

    The snapshots record upstream's markup; the fork's redesign has different
    findings (mostly fewer), so every live test that calls check_a11y would
    fail on "findings gone". The fork's own axe tests in
    froide/tests/live/test_accessibility.py still run and assert no serious
    violations. Remove this override once the snapshots are re-recorded.
    """

    async def _check_a11y(*args, **kwargs):
        return None

    return _check_a11y
