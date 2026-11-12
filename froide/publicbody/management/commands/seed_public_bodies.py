import csv
import json

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from froide.helper.search.utils import trigger_search_index_update_qs
from froide.helper.text_utils import slugify
from froide.publicbody.csv_import import CSVImporter
from froide.publicbody.models import (
    Category,
    Classification,
    FoiLaw,
    Jurisdiction,
    PublicBody,
)

from .seed_ireland_law import NATIONAL_LAW_ID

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


def county_jurisdiction_slug(local_authority_slug):
    """Derive a county jurisdiction slug from a local-authority dataset slug.

    All 31 local authorities in the dataset share the ``-council`` suffix;
    stripping it yields the county jurisdiction slugs:
      carlow-county-council -> carlow-county, cork-city-council -> cork-city,
      cork-county-council -> cork-county, donegal-county-council -> donegal-county,
      dublin-city-council -> dublin-city, dun-laoghaire-rathdown-county-council
      -> dun-laoghaire-rathdown-county, fingal-county-council -> fingal-county,
      galway-city-council -> galway-city, galway-county-council -> galway-county,
      kerry-county-council -> kerry-county, kildare-county-council -> kildare-county,
      kilkenny-county-council -> kilkenny-county, laois-county-council -> laois-county,
      leitrim-county-council -> leitrim-county, limerick-city-and-county-council
      -> limerick-city-and-county, longford-county-council -> longford-county,
      louth-county-council -> louth-county, mayo-county-council -> mayo-county,
      meath-county-council -> meath-county, monaghan-county-council -> monaghan-county,
      offaly-county-council -> offaly-county, roscommon-county-council
      -> roscommon-county, sligo-county-council -> sligo-county,
      south-dublin-county-council -> south-dublin-county,
      tipperary-county-council -> tipperary-county,
      waterford-city-and-county-council -> waterford-city-and-county,
      westmeath-county-council -> westmeath-county,
      wexford-county-council -> wexford-county, wicklow-county-council
      -> wicklow-county.
    """
    suffix = "-council"
    if local_authority_slug.endswith(suffix):
        return local_authority_slug[: -len(suffix)]
    return local_authority_slug


def county_jurisdiction_name(local_authority_name):
    """Derive a jurisdiction name from a local-authority dataset name.

    Drops the trailing `` Council`` word (e.g. "Carlow County Council" ->
    "Carlow County", "Limerick City and County Council" -> "Limerick City and
    County"). All 31 local authorities share the trailing word.
    """
    suffix = " Council"
    name = local_authority_name.strip()
    if name.endswith(suffix):
        return name[: -len(suffix)]
    return name


def build_county_jurisdiction_data(rows):
    """Derive county jurisdiction lookups from the local-authority rows.

    Returns ``(la_slug_to_county, gov_dept_id_to_county, county_names)``:
      - ``la_slug_to_county``: an LA's dataset slug -> its county slug
      - ``gov_dept_id_to_county``: an LA's dataset id -> its county slug (for
        bodies whose ``government_department_id`` is a local authority)
      - ``county_names``: county slug -> jurisdiction name

    Only FOI-subject local authorities are considered, keeping county
    jurisdictions aligned with the bodies that are actually seeded.
    """
    la_slug_to_county = {}
    gov_dept_id_to_county = {}
    county_names = {}
    for row in rows:
        if row["type"] != "local_authority" or row["foi_subject"] != "true":
            continue
        county_slug = county_jurisdiction_slug(row["slug"])
        la_slug_to_county[row["slug"]] = county_slug
        gov_dept_id_to_county[row["id"]] = county_slug
        county_names[county_slug] = county_jurisdiction_name(row["name"])
    return la_slug_to_county, gov_dept_id_to_county, county_names


def ensure_county_jurisdictions(county_names):
    """Idempotently create county jurisdictions; returns the number created.

    Called by seed_ireland_jurisdictions and defensively by seed_public_bodies
    so a standalone run still works without the county-jurisdiction command.
    """
    created = 0
    for slug, name in county_names.items():
        _, was_created = Jurisdiction.objects.get_or_create(
            slug=slug, defaults={"name": name, "rank": 2}
        )
        if was_created:
            created += 1
    return created


def select_jurisdiction_slug(row, la_slug_to_county, gov_dept_id_to_county):
    """Pick a row's jurisdiction: LAs go to their county, bodies whose parent
    is a local authority follow that county, everything else stays national."""
    if row["type"] == "local_authority":
        return la_slug_to_county.get(row["slug"], "ireland")
    return gov_dept_id_to_county.get(row["government_department_id"], "ireland")


def add_national_law(pb):
    """Attach the national FOI law to a body (county bodies are lawless).

    CSVImporter.import_row clears a body's ``laws`` on update and re-adds only
    the jurisdiction's laws; county jurisdictions have none, so re-add the
    national law after every import. Skipped when the law has not been created
    so seed_public_bodies stays runnable without seed_ireland_law.
    """
    law = FoiLaw.objects.filter(pk=NATIONAL_LAW_ID).first()
    if law is not None:
        pb.laws.add(law)


def references_to(pb):
    """
    Names of every relation that still points at pb (requests, messages,
    child bodies, change proposals, ...). Rows of pb's own M2M through
    tables (laws, categories via taggit, regions, ...) don't count: they
    belong to pb.
    """
    own_through = {
        getattr(f, "through", None) or f.remote_field.through
        for f in PublicBody._meta.many_to_many
    }
    found = []
    for rel in PublicBody._meta.related_objects:
        model = rel.related_model
        if model in own_through:
            continue
        if model._base_manager.filter(**{rel.field.name: pb}).exists():
            found.append(f"{model._meta.label}.{rel.field.name}")
    return found


@transaction.atomic
def adopt_hand_made_bodies(rows):
    """
    A body created by hand or by another seed (e.g. the OIC mediator from
    seed_ireland_law) has no source_reference, so import_row would create a
    second body with the same slug. Adopt the existing body instead by
    giving it the CSV row's id, deleting any duplicate an earlier seed run
    already created. Refuses (and changes nothing) if that duplicate has
    requests or messages attached.
    """
    for row in rows:
        if row["foi_subject"] != "true":
            continue
        hand_made = PublicBody.non_filtered_objects.filter(
            Q(source_reference="") | Q(source_reference__isnull=True),
            slug=row["slug"],
        )
        if not hand_made.exists():
            continue
        if hand_made.count() > 1:
            raise CommandError(
                f"Several bodies without a source_reference have slug "
                f"{row['slug']!r}; merge them by hand first."
            )
        body = hand_made.get()
        duplicates = PublicBody.non_filtered_objects.filter(
            source_reference=row["id"]
        ).exclude(pk=body.pk)
        for dup in duplicates:
            # FoiLaw.mediator is SET_NULL: deleting a duplicate that is a
            # law's mediator would silently leave the law without one.
            FoiLaw.objects.filter(mediator=dup).update(mediator=body)
            refs = references_to(dup)
            if refs:
                raise CommandError(
                    f"Body {dup.pk} ({row['slug']!r}) duplicates hand-made body "
                    f"{body.pk} but is still referenced by {', '.join(refs)}; "
                    f"merge them by hand."
                )
            dup.delete()
        PublicBody.non_filtered_objects.filter(pk=body.pk).update(
            source_reference=row["id"]
        )


def transform_row(row, la_slug_to_county, gov_dept_id_to_county):
    classification_name, _slug = TYPE_TO_CLASSIFICATION[row["type"]]
    transformed = {
        "name": row["name"],
        "slug": row["slug"],
        "url": row["website"],
        "source_reference": row["id"],
        "jurisdiction__slug": select_jurisdiction_slug(
            row, la_slug_to_county, gov_dept_id_to_county
        ),
        "classification": classification_name,
        "extra_data": json.dumps(build_extra_data(row)),
    }
    # Always set email, even to "": the CSV is authoritative, so an address
    # the data repo removes must be cleared rather than left live.
    transformed["email"] = select_email(row)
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
        parser.add_argument(
            "--keep-email",
            action="append",
            default=[],
            metavar="SLUG",
            help=(
                "Leave this body's existing email untouched (e.g. an address "
                "set by hand in the admin). Repeatable."
            ),
        )

    def handle(self, *args, **options):
        ensure_classifications()

        with open(options["csv_path"], newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))

        adopt_hand_made_bodies(rows)

        la_slug_to_county, gov_dept_id_to_county, county_names = (
            build_county_jurisdiction_data(rows)
        )
        ensure_county_jurisdictions(county_names)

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

            transformed = transform_row(row, la_slug_to_county, gov_dept_id_to_county)
            if row["slug"] in options["keep_email"]:
                del transformed["email"]
            jurisdiction_slug = transformed["jurisdiction__slug"]
            pb = importer.import_row(transformed)
            pb.categories.set([category])
            if jurisdiction_slug != "ireland":
                add_national_law(pb)
            uri_to_pb_id[row["id"]] = pb.id

            if existed:
                updated += 1
            else:
                created += 1
            # import_row returns the instance fetched *before* its queryset
            # update, so pb.email may be stale; count what this run wrote.
            if transformed.get("email", pb.email):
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
