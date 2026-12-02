from django.urls import reverse

import pytest
from axe_playwright_python.async_playwright import Axe
from playwright.async_api import Page

from froide.foirequest.tests import factories

from .utils import do_login

pytestmark = [pytest.mark.django_db, pytest.mark.asyncio(loop_scope="session")]


async def assert_no_serious_violations(page: Page, url: str):
    await page.goto(url)
    axe = Axe()
    results = await axe.run(page)
    serious = [
        v
        for v in results.response["violations"]
        if v["impact"] in ("serious", "critical")
    ]
    assert not serious, "\n".join(
        f"{v['id']} ({v['impact']}): {v['description']} — {v['helpUrl']}\n"
        + "\n".join("    " + n["html"][:200] for n in v["nodes"])
        for v in serious
    )


async def test_homepage_accessible(page: Page, live_server):
    await assert_no_serious_violations(page, live_server.url + "/")


async def test_request_list_accessible(page: Page, live_server):
    await assert_no_serious_violations(
        page, live_server.url + reverse("foirequest-list")
    )


async def test_public_body_list_accessible(
    page: Page, live_server, public_body_with_index
):
    await assert_no_serious_violations(
        page, live_server.url + reverse("publicbody-list")
    )


async def test_request_detail_accessible(page: Page, live_server):
    req = factories.FoiRequestFactory.create()
    await assert_no_serious_violations(page, live_server.url + req.get_absolute_url())


async def test_login_page_accessible(page: Page, live_server):
    await assert_no_serious_violations(page, live_server.url + reverse("account-login"))


@pytest.mark.django_db
@pytest.mark.asyncio(loop_scope="session")
async def test_account_dashboard_accessible(page: Page, live_server, dummy_user):
    await do_login(page, live_server)
    await assert_no_serious_violations(page, live_server.url + reverse("account-show"))


@pytest.mark.django_db
@pytest.mark.asyncio(loop_scope="session")
async def test_account_requests_accessible(page: Page, live_server, dummy_user):
    await do_login(page, live_server)
    await assert_no_serious_violations(
        page, live_server.url + reverse("account-requests")
    )


@pytest.mark.django_db
@pytest.mark.asyncio(loop_scope="session")
async def test_account_drafts_accessible(page: Page, live_server, dummy_user):
    await do_login(page, live_server)
    await assert_no_serious_violations(
        page, live_server.url + reverse("account-drafts")
    )


@pytest.mark.django_db
@pytest.mark.asyncio(loop_scope="session")
async def test_account_following_accessible(page: Page, live_server, dummy_user):
    await do_login(page, live_server)
    await assert_no_serious_violations(
        page, live_server.url + reverse("account-following")
    )


@pytest.mark.django_db
@pytest.mark.asyncio(loop_scope="session")
async def test_account_settings_accessible(page: Page, live_server, dummy_user):
    await do_login(page, live_server)
    await assert_no_serious_violations(
        page, live_server.url + reverse("account-settings")
    )


@pytest.mark.django_db
@pytest.mark.asyncio(loop_scope="session")
async def test_account_profile_accessible(page: Page, live_server, dummy_user):
    await do_login(page, live_server)
    await assert_no_serious_violations(
        page, live_server.url + reverse("account-profile_redirect")
    )


@pytest.mark.django_db
@pytest.mark.asyncio(loop_scope="session")
async def test_owned_request_detail_accessible(page: Page, live_server, dummy_user):
    req = factories.FoiRequestFactory.create(user=dummy_user)
    factories.FoiMessageFactory.create(request=req, sender_user=dummy_user)
    await do_login(page, live_server)
    await assert_no_serious_violations(page, live_server.url + req.get_absolute_url())
