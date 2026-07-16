from django.core.management import call_command

import pytest

from froide.publicbody.models import FoiLaw, Jurisdiction, PublicBody


@pytest.mark.django_db
def test_seed_ireland_law_creates_expected_records():
    call_command("seed_ireland_law")

    jurisdiction = Jurisdiction.objects.get(slug="ireland")
    assert jurisdiction.name == "Ireland"

    oic = PublicBody.objects.get(slug="office-of-the-information-commissioner")
    assert oic.jurisdiction_id == jurisdiction.id

    law = FoiLaw.objects.get(id=1)
    assert law.name == "Freedom of Information Act 2014"
    assert law.jurisdiction_id == jurisdiction.id
    assert law.mediator_id == oic.id
    assert law.max_response_time == 20
    assert law.max_response_time_unit == "working_day"
    assert law.scale_of_fees
    assert "Section 28" in law.refusal_reasons


@pytest.mark.django_db
def test_seed_ireland_law_is_idempotent():
    call_command("seed_ireland_law")
    call_command("seed_ireland_law")

    assert Jurisdiction.objects.filter(slug="ireland").count() == 1
    assert (
        PublicBody.objects.filter(slug="office-of-the-information-commissioner").count()
        == 1
    )
    assert FoiLaw.objects.filter(id=1).count() == 1


@pytest.mark.django_db
def test_seeded_law_calculates_due_date_skipping_st_patricks_day():
    from datetime import datetime

    from django.test import override_settings

    from froide.helper.date_utils import (
        irish_august_bank_holiday,
        irish_june_bank_holiday,
        irish_may_bank_holiday,
        irish_october_bank_holiday,
        irish_st_brigids_day,
    )

    call_command("seed_ireland_law")
    law = FoiLaw.objects.get(id=1)

    with override_settings(
        HOLIDAYS=[(1, 1), (3, 17), (12, 25), (12, 26)],
        HOLIDAYS_WEEKENDS=True,
        HOLIDAYS_FOR_EASTER=(1,),
        HOLIDAYS_DYNAMIC=[
            irish_st_brigids_day,
            irish_may_bank_holiday,
            irish_june_bank_holiday,
            irish_august_bank_holiday,
            irish_october_bank_holiday,
        ],
    ):
        due = law.calculate_due_date(date=datetime(2026, 3, 9), value=6)

    assert due.date() == datetime(2026, 3, 18).date()
