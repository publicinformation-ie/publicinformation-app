from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = (
        "Seed historical FOI requests into Froide. NOT YET IMPLEMENTED: "
        "the source format/volume for these requests was an explicit open "
        "question in the Phase P spec (docs/superpowers/specs, Section 6, "
        "Open Question 2) and was deliberately deferred rather than guessed "
        "at. Before implementing, get the actual export format and volume "
        "from the maintainer, then replace this stub with a real importer "
        "modeled on the seed_public_bodies management command's structure."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Preview what would be imported without writing anything.",
        )

    def handle(self, *args, **options):
        raise CommandError(
            "seed_historical_requests is not implemented yet — see --help."
        )
