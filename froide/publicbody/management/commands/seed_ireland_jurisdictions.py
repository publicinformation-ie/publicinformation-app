import csv

from django.core.management.base import BaseCommand

from froide.publicbody.models import Jurisdiction

from .seed_public_bodies import (
    DEFAULT_SOURCE,
    build_county_jurisdiction_data,
    ensure_county_jurisdictions,
)


class Command(BaseCommand):
    help = (
        "Idempotently creates one county Jurisdiction per local_authority "
        "body in the public-bodies dataset. Run before seed_public_bodies so "
        "county bodies can be assigned to their county."
    )

    def add_arguments(self, parser):
        parser.add_argument("csv_path", nargs="?", default=str(DEFAULT_SOURCE))

    def handle(self, *args, **options):
        with open(options["csv_path"], newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))

        _, _, county_names = build_county_jurisdiction_data(rows)
        created = ensure_county_jurisdictions(county_names)

        self.stdout.write(
            f"County jurisdictions: {len(county_names)} in dataset, "
            f"{created} created, "
            f"{Jurisdiction.objects.filter(rank=2).count()} total."
        )
