import csv
import json

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from froide.helper.search.utils import trigger_search_index_update_qs
from froide.helper.text_utils import slugify
from froide.publicbody.csv_import import CSVImporter
from froide.publicbody.models import Category, Classification, PublicBody

DEFAULT_SOURCE = (
    settings.BASE_DIR.parent
    / "publicinformation-data"
    / "public"
    / "latest"
    / "public-bodies"
    / "public-bodies.csv"
)

TYPE_TO_CLASSIFICATION = {
    "department": ("Government Department", "government-department"),
    "local_authority": ("Local Authority", "local-authority"),
    "public_body": ("Public Body", "public-body"),
}

# CSO/crawl-status fields kept for future disclosure-log linking and data
# provenance, but not modelled as first-class PublicBody fields yet.
EXTRA_DATA_FIELDS = [
    "foi_scope",
    "parent_id",
    "parent_name",
    "government_department",
    "sector",
    "legal_status",
    "nace_code",
    "nace_section",
    "nace_division",
    "nace_group",
    "nace_class",
    "nace_class_name",
    "cro",
    "data_vintage",
    "aegis",
    "legal_entity_type",
]


def ensure_classifications():
    for name, slug in TYPE_TO_CLASSIFICATION.values():
        try:
            Classification.objects.get(name=name)
        except Classification.DoesNotExist:
            Classification.add_root(name=name, slug=slug)


def get_or_create_category(name, cache):
    if name in cache:
        return cache[name]
    try:
        category = Category.objects.get(name=name)
    except Category.DoesNotExist:
        category = Category.add_root(name=name, slug=slugify(name), is_topic=True)
    cache[name] = category
    return category


def select_email(row):
    if row["foi_email_verified"] == "true" and row["foi_email_email"]:
        return row["foi_email_email"]
    return row["contact_email"]


def build_extra_data(row):
    data = {field: row[field] for field in EXTRA_DATA_FIELDS}
    data["foi_subject"] = row["foi_subject"] == "true"
    data["is_commercial"] = row["is_commercial"] == "true"
    data["is_financial"] = row["is_financial"] == "true"
    return data


def transform_row(row):
    classification_name, _slug = TYPE_TO_CLASSIFICATION[row["type"]]
    transformed = {
        "name": row["name"],
        "slug": row["slug"],
        "url": row["website"],
        "source_reference": row["id"],
        "jurisdiction__slug": "ireland",
        "classification": classification_name,
        "extra_data": json.dumps(build_extra_data(row)),
    }
    email = select_email(row)
    if email:
        transformed["email"] = email
    return transformed


class Command(BaseCommand):
    help = (
        "One-way seed of Irish public bodies from the publicinformation-data "
        "repo's public-bodies.csv into Froide's PublicBody directory. "
        "Requires the Ireland jurisdiction to already exist "
        "(run seed_ireland_law first)."
    )

    def add_arguments(self, parser):
        parser.add_argument("csv_path", nargs="?", default=str(DEFAULT_SOURCE))

    def handle(self, *args, **options):
        ensure_classifications()

        with open(options["csv_path"], newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))

        importer = CSVImporter()
        importer.import_time = timezone.now()
        category_cache = {}
        uri_to_pb_id = {}
        created = 0
        updated = 0
        with_email = 0
        skipped = 0

        for row in rows:
            if row["foi_subject"] != "true":
                skipped += 1
                continue

            if row["type"] not in TYPE_TO_CLASSIFICATION:
                self.stderr.write(
                    f"Skipping {row['id']}: unrecognized type {row['type']!r}"
                )
                skipped += 1
                continue

            category = get_or_create_category(row["nace_section_name"], category_cache)
            existed = PublicBody.non_filtered_objects.filter(
                source_reference=row["id"]
            ).exists()

            pb = importer.import_row(transform_row(row))
            pb.categories.set([category])
            uri_to_pb_id[row["id"]] = pb.id

            if existed:
                updated += 1
            else:
                created += 1
            if pb.email:
                with_email += 1

        for row in rows:
            if row["foi_subject"] != "true":
                continue
            dept_uri = row["government_department_id"]
            if not dept_uri or dept_uri == row["id"]:
                continue
            parent_id = uri_to_pb_id.get(dept_uri)
            if parent_id is not None:
                PublicBody.non_filtered_objects.filter(
                    source_reference=row["id"]
                ).update(parent_id=parent_id)

        # Row-level .update() calls in import_row() bypass save signals, so
        # compensate the same way CSVImporter.import_from_file() does.
        updated_pbs = PublicBody.objects.filter(
            updated_at=importer.import_time
        ).exclude(created_at=importer.import_time)
        trigger_search_index_update_qs(updated_pbs)

        self.stdout.write(
            f"Seeded {created + updated} public bodies "
            f"({skipped} skipped as not FOI-subject or unrecognized type, "
            f"{created} created, "
            f"{updated} updated, {with_email} with a known FOI email)."
        )
