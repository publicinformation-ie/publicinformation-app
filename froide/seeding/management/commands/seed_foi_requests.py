from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from froide.seeding.manifest import ManifestError, load_manifests, resolve_public_body
from froide.seeding.seeder import seed_request

User = get_user_model()


class Command(BaseCommand):
    help = (
        "Seed already-completed FOI requests (submitted off-platform, with "
        "the response received by email) so they can be published. Takes a "
        "directory of JSON manifests. See docs/DEV_SEEDING.md for the format."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "directory",
            help="Directory containing one JSON manifest per request.",
        )
        parser.add_argument(
            "--confirm-reviewed",
            action="store_true",
            help=(
                "Required for a write run. Confirms every attachment has "
                "already been redacted and reviewed for third-party data."
            ),
        )

    def handle(self, **options):
        try:
            manifests = load_manifests(Path(options["directory"]))
        except ManifestError as exc:
            raise CommandError(str(exc)) from None

        for manifest in manifests:
            try:
                public_body = resolve_public_body(manifest.data["public_body"])
            except ManifestError as exc:
                raise CommandError(f"{manifest.path.name}: {exc}") from None
            user = self._resolve_user(manifest)
            foirequest, created = seed_request(manifest, user, public_body)
            verb = "Seeded" if created else "Updated"
            self.stdout.write(
                self.style.SUCCESS(
                    f"{verb} FoiRequest #{foirequest.pk} ({foirequest.title!r}) "
                    f"-> {settings.SITE_URL}{foirequest.get_absolute_url()}"
                )
            )

    def _resolve_user(self, manifest):
        email = manifest.data.get("user_email")
        if not email:
            raise CommandError(f"{manifest.path.name}: manifest must set 'user_email'")
        try:
            return User.objects.get(email=email)
        except User.DoesNotExist:
            raise CommandError(
                f"{manifest.path.name}: no user with email {email!r}"
            ) from None
