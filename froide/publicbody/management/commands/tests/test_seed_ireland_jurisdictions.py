import csv

from django.core.management import call_command

import pytest

from froide.publicbody.models import Jurisdiction

CSV_FIELDS = ["id", "name", "type", "slug", "foi_subject"]


def make_row(**overrides):
    row = dict.fromkeys(CSV_FIELDS, "")
    row.update(overrides)
    return row


def write_csv(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(rows)


@pytest.mark.django_db
def test_seed_ireland_jurisdictions_creates_county_jurisdictions(tmp_path):
    csv_path = tmp_path / "public-bodies.csv"
    write_csv(
        csv_path,
        [
            make_row(
                id="https://data.publicinformation.ie/body/carlow-county-council",
                name="Carlow County Council",
                type="local_authority",
                slug="carlow-county-council",
                foi_subject="true",
            ),
            make_row(
                id="https://data.publicinformation.ie/body/cork-city-council",
                name="Cork City Council",
                type="local_authority",
                slug="cork-city-council",
                foi_subject="true",
            ),
            make_row(
                id=(
                    "https://data.publicinformation.ie/body/"
                    "limerick-city-and-county-council"
                ),
                name="Limerick City and County Council",
                type="local_authority",
                slug="limerick-city-and-county-council",
                foi_subject="true",
            ),
            make_row(
                id=(
                    "https://data.publicinformation.ie/body/"
                    "dun-laoghaire-rathdown-county-council"
                ),
                name="Dun Laoghaire Rathdown County Council",
                type="local_authority",
                slug="dun-laoghaire-rathdown-county-council",
                foi_subject="true",
            ),
            make_row(
                id="https://data.publicinformation.ie/body/department-of-health",
                name="Department of Health",
                type="department",
                slug="department-of-health",
                foi_subject="true",
            ),
        ],
    )

    call_command("seed_ireland_jurisdictions", str(csv_path))

    assert Jurisdiction.objects.count() == 4

    carlow = Jurisdiction.objects.get(slug="carlow-county")
    assert carlow.name == "Carlow County"
    assert carlow.rank == 2

    assert Jurisdiction.objects.get(slug="cork-city").name == "Cork City"
    assert (
        Jurisdiction.objects.get(slug="limerick-city-and-county").name
        == "Limerick City and County"
    )
    assert (
        Jurisdiction.objects.get(slug="dun-laoghaire-rathdown-county").name
        == "Dun Laoghaire Rathdown County"
    )


@pytest.mark.django_db
def test_seed_ireland_jurisdictions_is_idempotent(tmp_path):
    csv_path = tmp_path / "public-bodies.csv"
    write_csv(
        csv_path,
        [
            make_row(
                id="https://data.publicinformation.ie/body/carlow-county-council",
                name="Carlow County Council",
                type="local_authority",
                slug="carlow-county-council",
                foi_subject="true",
            ),
        ],
    )

    call_command("seed_ireland_jurisdictions", str(csv_path))
    call_command("seed_ireland_jurisdictions", str(csv_path))

    assert Jurisdiction.objects.filter(slug="carlow-county").count() == 1


@pytest.mark.django_db
def test_seed_ireland_jurisdictions_ignores_non_local_authorities(tmp_path):
    csv_path = tmp_path / "public-bodies.csv"
    write_csv(
        csv_path,
        [
            make_row(
                id="https://data.publicinformation.ie/body/department-of-health",
                name="Department of Health",
                type="department",
                slug="department-of-health",
                foi_subject="true",
            ),
            make_row(
                id="https://data.publicinformation.ie/body/hse",
                name="Health Service Executive",
                type="public_body",
                slug="hse",
                foi_subject="true",
            ),
            make_row(
                id="https://data.publicinformation.ie/body/non-foi-council",
                name="Non FOI Council",
                type="local_authority",
                slug="non-foi-council",
                foi_subject="false",
            ),
        ],
    )

    call_command("seed_ireland_jurisdictions", str(csv_path))

    assert Jurisdiction.objects.count() == 0
