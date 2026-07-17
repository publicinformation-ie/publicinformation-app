from django.urls import reverse

import pytest
from axe_playwright_python.async_playwright import Axe
from playwright.async_api import Page

from froide.foirequest.tests import factories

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
        f"{v['id']} ({v['impact']}): {v['description']} — {v['helpUrl']}"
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
