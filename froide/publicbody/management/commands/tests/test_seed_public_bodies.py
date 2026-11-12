import csv
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command

import pytest

from froide.publicbody.factories import JurisdictionFactory
from froide.publicbody.models import (
    Category,
    Classification,
    FoiLaw,
    Jurisdiction,
    PublicBody,
)

User = get_user_model()

CSV_FIELDS = [
    "id",
    "name",
    "type",
    "website",
    "foi_subject",
    "foi_scope",
    "contact_email",
    "slug",
    "parent_id",
    "parent_name",
    "government_department_id",
    "government_department",
    "sector",
    "legal_status",
    "nace_code",
    "nace_section",
    "nace_section_name",
    "nace_division",
    "nace_group",
    "nace_class",
    "nace_class_name",
    "cro",
    "data_vintage",
    "is_commercial",
    "is_financial",
    "aegis",
    "legal_entity_type",
    "website_url_url",
    "website_url_status",
    "website_url_verified",
    "foi_page_url",
    "foi_page_status",
    "foi_page_verified",
    "foi_email_email",
    "foi_email_status",
    "foi_email_verified",
    "disclosures_page_url",
    "disclosures_page_status",
    "disclosures_page_verified",
    "disclosure_files_total",
    "disclosure_files_valid",
    "disclosure_files_failed",
    "disclosure_files_status",
    "foi_requests_valid",
    "foi_requests_errors",
    "foi_requests_status",
]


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
def test_seed_public_bodies_creates_expected_records(tmp_path):
    User.objects.create_user(username="test_user", email="test@example.com")
    JurisdictionFactory(slug="ireland", name="Ireland")

    csv_path = tmp_path / "public-bodies.csv"
    write_csv(
        csv_path,
        [
            make_row(
                id="https://data.publicinformation.ie/body/department-of-health",
                name="Department of Health",
                type="department",
                website="https://www.gov.ie/health",
                foi_subject="true",
                slug="department-of-health",
                nace_section_name=(
                    "Public administration and defence; compulsory social security"
                ),
                contact_email="foi@health.example.invalid",
            ),
            make_row(
                id="https://data.publicinformation.ie/body/hse",
                name="Health Service Executive",
                type="public_body",
                website="https://www.hse.ie",
                foi_subject="true",
                slug="hse",
                government_department_id=(
                    "https://data.publicinformation.ie/body/department-of-health"
                ),
                government_department="Department of Health",
                nace_section_name="Human health and social work activities",
                contact_email="info@hse.example.invalid",
                foi_email_email="foi@hse.example.invalid",
                foi_email_verified="true",
            ),
            make_row(
                id="https://data.publicinformation.ie/body/no-email-body",
                name="No Email Body",
                type="local_authority",
                foi_subject="true",
                slug="no-email-body",
                nace_section_name=(
                    "Water supply; sewerage, waste management and remediation "
                    "activities"
                ),
            ),
            make_row(
                id="https://data.publicinformation.ie/body/not-foi-subject-body",
                name="Not FOI Subject Body",
                type="local_authority",
                foi_subject="false",
                slug="not-foi-subject-body",
                nace_section_name=(
                    "Water supply; sewerage, waste management and remediation "
                    "activities"
                ),
                contact_email="ignored@example.invalid",
            ),
        ],
    )

    call_command("seed_public_bodies", str(csv_path))

    # the not-foi-subject row must not be seeded at all, regardless of
    # having an email
    assert PublicBody.non_filtered_objects.count() == 3
    assert not PublicBody.non_filtered_objects.filter(
        slug="not-foi-subject-body"
    ).exists()

    dept = PublicBody.non_filtered_objects.get(slug="department-of-health")
    assert dept.classification.name == "Government Department"
    assert dept.email == "foi@health.example.invalid"
    assert dept.source_reference == (
        "https://data.publicinformation.ie/body/department-of-health"
    )
    assert [c.name for c in dept.categories.all()] == [
        "Public administration and defence; compulsory social security"
    ]

    hse = PublicBody.non_filtered_objects.get(slug="hse")
    # verified foi_email takes precedence over contact_email
    assert hse.email == "foi@hse.example.invalid"
    assert hse.parent_id == dept.id

    no_email = PublicBody.non_filtered_objects.get(slug="no-email-body")
    assert no_email.email == ""
    assert no_email.classification.name == "Local Authority"
    # a NACE section name containing a comma must not be mis-split into
    # two bogus category lookups
    assert [c.name for c in no_email.categories.all()] == [
        "Water supply; sewerage, waste management and remediation activities"
    ]

    assert Classification.objects.filter(name="Government Department").exists()
    assert Classification.objects.filter(name="Public Body").exists()
    assert Classification.objects.filter(name="Local Authority").exists()
    assert Category.objects.filter(
        name=("Water supply; sewerage, waste management and remediation activities")
    ).exists()

    # Froide's default manager hides bodies with no email from every
    # public-facing view — expected, not a bug in this seeder.
    assert not PublicBody.objects.filter(slug="no-email-body").exists()
    assert PublicBody.objects.filter(slug="hse").exists()


@pytest.mark.django_db
def test_seed_public_bodies_skips_non_foi_subject_rows(tmp_path):
    User.objects.create_user(username="test_user", email="test@example.com")
    JurisdictionFactory(slug="ireland", name="Ireland")

    csv_path = tmp_path / "public-bodies.csv"
    write_csv(
        csv_path,
        [
            make_row(
                id="https://data.publicinformation.ie/body/foi-subject-body",
                name="FOI Subject Body",
                type="public_body",
                foi_subject="true",
                slug="foi-subject-body",
                nace_section_name="Education",
                contact_email="foi@example.invalid",
            ),
            make_row(
                id="https://data.publicinformation.ie/body/commercial-semi-state",
                name="Commercial Semi-State",
                type="public_body",
                foi_subject="false",
                slug="commercial-semi-state",
                nace_section_name="Manufacturing",
                contact_email="info@example.invalid",
            ),
        ],
    )

    call_command("seed_public_bodies", str(csv_path))

    # only the foi_subject=true row is seeded, regardless of email presence
    assert PublicBody.non_filtered_objects.count() == 1
    assert PublicBody.non_filtered_objects.filter(slug="foi-subject-body").exists()
    assert not PublicBody.non_filtered_objects.filter(
        slug="commercial-semi-state"
    ).exists()

    # the skipped row's category/classification must not be created as an
    # orphan
    assert not Category.objects.filter(name="Manufacturing").exists()


@pytest.mark.django_db
def test_seed_public_bodies_skips_unrecognized_type(tmp_path):
    User.objects.create_user(username="test_user", email="test@example.com")
    JurisdictionFactory(slug="ireland", name="Ireland")

    csv_path = tmp_path / "public-bodies.csv"
    write_csv(
        csv_path,
        [
            make_row(
                id="https://data.publicinformation.ie/body/foi-subject-body",
                name="FOI Subject Body",
                type="public_body",
                foi_subject="true",
                slug="foi-subject-body",
                nace_section_name="Education",
                contact_email="foi@example.invalid",
            ),
            make_row(
                id="https://data.publicinformation.ie/body/unrecognized-type-body",
                name="Unrecognized Type Body",
                type="tribunal",
                foi_subject="true",
                slug="unrecognized-type-body",
                nace_section_name="Justice",
                contact_email="foi2@example.invalid",
            ),
        ],
    )

    call_command("seed_public_bodies", str(csv_path))

    # a recognized-type row after an unrecognized one is still seeded — the
    # bad row doesn't abort the run
    assert PublicBody.non_filtered_objects.count() == 1
    assert PublicBody.non_filtered_objects.filter(slug="foi-subject-body").exists()
    assert not PublicBody.non_filtered_objects.filter(
        slug="unrecognized-type-body"
    ).exists()
    assert not Category.objects.filter(name="Justice").exists()


@pytest.mark.django_db
def test_seed_public_bodies_is_idempotent(tmp_path):
    User.objects.create_user(username="test_user", email="test@example.com")
    JurisdictionFactory(slug="ireland", name="Ireland")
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
                nace_section_name=(
                    "Public administration and defence; compulsory social security"
                ),
                contact_email="foi@health.example.invalid",
            )
        ],
    )

    call_command("seed_public_bodies", str(csv_path))
    call_command("seed_public_bodies", str(csv_path))

    assert (
        PublicBody.non_filtered_objects.filter(
            source_reference=(
                "https://data.publicinformation.ie/body/department-of-health"
            )
        ).count()
        == 1
    )
    assert Classification.objects.filter(name="Government Department").count() == 1
    assert (
        Category.objects.filter(
            name=("Public administration and defence; compulsory social security")
        ).count()
        == 1
    )


@pytest.mark.django_db
def test_seed_public_bodies_assigns_county_jurisdictions(tmp_path):
    User.objects.create_user(username="test_user", email="test@example.com")
    call_command("seed_ireland_law")

    csv_path = tmp_path / "public-bodies.csv"
    carlow_id = "https://data.publicinformation.ie/body/carlow-county-council"
    write_csv(
        csv_path,
        [
            make_row(
                id=carlow_id,
                name="Carlow County Council",
                type="local_authority",
                website="https://www.carlowcoco.ie",
                foi_subject="true",
                slug="carlow-county-council",
                nace_section_name=(
                    "Public administration and defence; compulsory social security"
                ),
                contact_email="foi@carlow.example.invalid",
            ),
            make_row(
                id="https://data.publicinformation.ie/body/carlow-county-library",
                name="Carlow County Library",
                type="public_body",
                website="https://www.carlowcoco.ie/library",
                foi_subject="true",
                slug="carlow-county-library",
                government_department_id=carlow_id,
                government_department="Carlow County Council",
                nace_section_name=(
                    "Public administration and defence; compulsory social security"
                ),
                contact_email="library@carlow.example.invalid",
            ),
            make_row(
                id="https://data.publicinformation.ie/body/department-of-health",
                name="Department of Health",
                type="department",
                website="https://www.gov.ie/health",
                foi_subject="true",
                slug="department-of-health",
                nace_section_name=(
                    "Public administration and defence; compulsory social security"
                ),
                contact_email="foi@health.example.invalid",
            ),
        ],
    )

    call_command("seed_public_bodies", str(csv_path))

    la = PublicBody.non_filtered_objects.get(slug="carlow-county-council")
    assert la.jurisdiction.slug == "carlow-county"
    assert la.jurisdiction.rank == 2
    assert list(la.laws.values_list("id", flat=True)) == [1]

    # a body whose government_department_id is a local authority follows
    # that council's county jurisdiction
    child = PublicBody.non_filtered_objects.get(slug="carlow-county-library")
    assert child.jurisdiction.slug == "carlow-county"
    assert child.parent_id == la.id
    assert list(child.laws.values_list("id", flat=True)) == [1]

    dept = PublicBody.non_filtered_objects.get(slug="department-of-health")
    assert dept.jurisdiction.slug == "ireland"


@pytest.mark.django_db
def test_seed_public_bodies_rerun_preserves_county_law(tmp_path):
    User.objects.create_user(username="test_user", email="test@example.com")
    call_command("seed_ireland_law")

    csv_path = tmp_path / "public-bodies.csv"
    write_csv(
        csv_path,
        [
            make_row(
                id="https://data.publicinformation.ie/body/carlow-county-council",
                name="Carlow County Council",
                type="local_authority",
                website="https://www.carlowcoco.ie",
                foi_subject="true",
                slug="carlow-county-council",
                nace_section_name=(
                    "Public administration and defence; compulsory social security"
                ),
                contact_email="foi@carlow.example.invalid",
            ),
        ],
    )

    call_command("seed_public_bodies", str(csv_path))
    call_command("seed_public_bodies", str(csv_path))

    assert Jurisdiction.objects.filter(slug="carlow-county").count() == 1
    la = PublicBody.non_filtered_objects.get(slug="carlow-county-council")
    assert la.jurisdiction.slug == "carlow-county"
    # import_row clears laws on update, so the seeder must re-attach the
    # national law on every run
    assert list(la.laws.values_list("id", flat=True)) == [1]


DEPT_URI = "https://data.publicinformation.ie/body/department-of-health"


def dept_row(**overrides):
    return make_row(
        id=DEPT_URI,
        name="Department of Health",
        type="department",
        slug="department-of-health",
        foi_subject="true",
        nace_section_name="Public administration and defence",
        **overrides,
    )


def seed_dept(tmp_path, *args, **row_overrides):
    csv_path = tmp_path / "public-bodies.csv"
    write_csv(csv_path, [dept_row(**row_overrides)])
    out = StringIO()
    call_command("seed_public_bodies", str(csv_path), *args, stdout=out)
    return out.getvalue()


@pytest.fixture
def seed_env(db):
    User.objects.create_user(username="test_user", email="test@example.com")
    JurisdictionFactory(slug="ireland", name="Ireland")


@pytest.mark.django_db
def test_reseed_clears_email_removed_from_csv(tmp_path, seed_env):
    seed_dept(tmp_path, contact_email="wrong@other.example.invalid")

    seed_dept(tmp_path, contact_email="")

    assert PublicBody.non_filtered_objects.get(source_reference=DEPT_URI).email == ""


@pytest.mark.django_db
def test_reseed_keeps_email_for_keep_email_slug(tmp_path, seed_env):
    seed_dept(tmp_path, contact_email="foi@health.example.invalid")
    PublicBody.non_filtered_objects.filter(source_reference=DEPT_URI).update(
        email="hand-set@health.example.invalid"
    )

    seed_dept(
        tmp_path,
        "--keep-email",
        "department-of-health",
        contact_email="",
    )

    assert (
        PublicBody.non_filtered_objects.get(source_reference=DEPT_URI).email
        == "hand-set@health.example.invalid"
    )


@pytest.mark.django_db
def test_summary_counts_emails_written_by_this_run(tmp_path, seed_env):
    seed_dept(tmp_path, contact_email="")

    out = seed_dept(tmp_path, contact_email="foi@health.example.invalid")

    assert "1 with a known FOI email" in out


OIC_SLUG = "office-of-the-information-commissioner"
OIC_URI = f"https://data.publicinformation.ie/body/{OIC_SLUG}"


def seed_oic_csv(tmp_path):
    csv_path = tmp_path / "public-bodies.csv"
    write_csv(
        csv_path,
        [
            make_row(
                id=OIC_URI,
                name="Office of the Information Commissioner",
                type="public_body",
                slug=OIC_SLUG,
                foi_subject="true",
                nace_section_name="Public administration and defence",
                contact_email="info@oic.example.invalid",
            )
        ],
    )
    call_command("seed_public_bodies", str(csv_path), stdout=StringIO())


@pytest.fixture
def law_env(db):
    User.objects.create_user(username="test_user", email="test@example.com")
    call_command("seed_ireland_law", stdout=StringIO())
    return PublicBody.non_filtered_objects.get(slug=OIC_SLUG)


@pytest.mark.django_db
def test_seed_adopts_hand_made_body_with_same_slug(tmp_path, law_env):
    seed_oic_csv(tmp_path)

    oic = PublicBody.non_filtered_objects.get(slug=OIC_SLUG)
    assert oic.pk == law_env.pk
    assert oic.source_reference == OIC_URI
    assert oic.email == "info@oic.example.invalid"


@pytest.mark.django_db
def test_seed_merges_existing_csv_duplicate_into_hand_made_body(tmp_path, law_env):
    PublicBody.non_filtered_objects.create(
        name="Office of the Information Commissioner",
        slug=OIC_SLUG,
        source_reference=OIC_URI,
        jurisdiction=law_env.jurisdiction,
    )

    seed_oic_csv(tmp_path)

    oic = PublicBody.non_filtered_objects.get(slug=OIC_SLUG)
    assert oic.pk == law_env.pk
    assert oic.source_reference == OIC_URI
    # seed_ireland_law's get_or_create(slug=...) must work again
    call_command("seed_ireland_law", stdout=StringIO())


@pytest.mark.django_db
def test_seed_refuses_to_delete_duplicate_with_requests(tmp_path, law_env):
    from django.core.management import CommandError

    from froide.foirequest.tests.factories import FoiRequestFactory

    dup = PublicBody.non_filtered_objects.create(
        name="Office of the Information Commissioner",
        slug=OIC_SLUG,
        source_reference=OIC_URI,
        jurisdiction=law_env.jurisdiction,
    )
    FoiRequestFactory(public_body=dup)

    with pytest.raises(CommandError, match=OIC_SLUG):
        seed_oic_csv(tmp_path)

    assert PublicBody.non_filtered_objects.filter(slug=OIC_SLUG).count() == 2


@pytest.mark.django_db
def test_seed_moves_law_mediator_from_duplicate_to_kept_body(tmp_path, law_env):
    dup = PublicBody.non_filtered_objects.create(
        name="Office of the Information Commissioner",
        slug=OIC_SLUG,
        source_reference=OIC_URI,
        jurisdiction=law_env.jurisdiction,
    )
    FoiLaw.objects.filter(pk=1).update(mediator=dup)

    seed_oic_csv(tmp_path)

    assert FoiLaw.objects.get(pk=1).mediator_id == law_env.pk


@pytest.mark.django_db
def test_seed_refuses_to_delete_duplicate_with_other_references(tmp_path, law_env):
    from django.core.management import CommandError

    dup = PublicBody.non_filtered_objects.create(
        name="Office of the Information Commissioner",
        slug=OIC_SLUG,
        source_reference=OIC_URI,
        jurisdiction=law_env.jurisdiction,
    )
    PublicBody.non_filtered_objects.create(
        name="Child body",
        slug="child-body",
        parent=dup,
        jurisdiction=law_env.jurisdiction,
    )

    with pytest.raises(CommandError, match=OIC_SLUG):
        seed_oic_csv(tmp_path)


@pytest.mark.django_db
def test_seed_merges_duplicate_created_by_a_real_seed_run(tmp_path, seed_env):
    seed_oic_csv(tmp_path)  # CSV body, with laws and categories attached
    hand_made = PublicBody.non_filtered_objects.create(
        name="Office of the Information Commissioner",
        slug=OIC_SLUG,
        jurisdiction=Jurisdiction.objects.get(slug="ireland"),
    )

    seed_oic_csv(tmp_path)

    assert list(
        PublicBody.non_filtered_objects.filter(slug=OIC_SLUG).values_list(
            "pk", flat=True
        )
    ) == [hand_made.pk]
