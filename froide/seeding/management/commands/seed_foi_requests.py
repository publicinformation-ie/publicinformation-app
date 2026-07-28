from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from froide.foirequest.models import FoiRequest
from froide.seeding.manifest import ManifestError, load_manifests, resolve_public_body
from froide.seeding.pdf_text import has_extractable_text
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
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Resolve everything and report, without writing.",
        )
        parser.add_argument(
            "--user",
            dest="user_email",
            help="Email of the owning account, overriding the manifests.",
        )

    def handle(self, **options):
        dry_run = options["dry_run"]

        if not dry_run and not options["confirm_reviewed"]:
            raise CommandError(
                "Refusing to write without --confirm-reviewed.\n"
                "Every attachment must already be redacted and reviewed for "
                "third-party personal data before it is published. Re-run with "
                "--dry-run to check the manifests first."
            )

        try:
            manifests = load_manifests(Path(options["directory"]))
        except ManifestError as exc:
            raise CommandError(str(exc)) from None

        plan = []
        for manifest in manifests:
            user = self._resolve_user(manifest, options["user_email"])
            try:
                public_body = resolve_public_body(manifest.data["public_body"])
            except ManifestError as exc:
                raise CommandError(f"{manifest.path.name}: {exc}") from None
            plan.append((manifest, user, public_body))

        self._check_attachments(plan)

        if dry_run:
            self._report_plan(plan)
            return

        for manifest, user, public_body in plan:
            try:
                foirequest, created = seed_request(manifest, user, public_body)
            except ManifestError as exc:
                raise CommandError(f"{manifest.path.name}: {exc}") from None
            verb = "Seeded" if created else "Updated"
            self.stdout.write(
                self.style.SUCCESS(
                    f"{verb} FoiRequest #{foirequest.pk} ({foirequest.title!r}) "
                    f"-> {settings.SITE_URL}{foirequest.get_absolute_url()}"
                )
            )

    def _resolve_user(self, manifest, override_email):
        email = override_email or manifest.data.get("user_email")
        if not email:
            raise CommandError(
                f"{manifest.path.name}: manifest must set 'user_email', or pass --user"
            )
        try:
            user = User.objects.get(email=email)
        except User.DoesNotExist:
            raise CommandError(
                f"{manifest.path.name}: no user with email {email!r}"
            ) from None
        if user.is_superuser:
            raise CommandError(
                f"Refusing to seed as {email!r}: it is a superuser. Seeded "
                "requests are publicly attributed to their owner, so use a "
                "dedicated publishing account, not the admin account."
            )
        return user

    def _report_plan(self, plan):
        for manifest, user, public_body in plan:
            existing = FoiRequest.objects.filter(reference=manifest.reference).first()
            action = f"UPDATE #{existing.pk}" if existing else "CREATE"
            self.stdout.write(
                f"{action}  {manifest.reference}  {manifest.title!r}\n"
                f"          body: {public_body.name} (pk={public_body.pk})\n"
                f"          user: {user.email}\n"
                f"          attachments: "
                f"{', '.join(p.name for p in manifest.attachment_paths) or 'none'}"
            )
        self.stdout.write(
            self.style.WARNING(f"Dry run: {len(plan)} manifest(s), no changes written.")
        )

    def _check_attachments(self, plan):
        missing = []
        textless = []
        for manifest, _user, _public_body in plan:
            for path in manifest.attachment_paths:
                if not path.exists():
                    missing.append(f"{manifest.reference}: {path}")
                elif not has_extractable_text(path):
                    textless.append(f"{manifest.reference}: {path.name}")

        if missing:
            raise CommandError("Attachment not found:\n  " + "\n  ".join(missing))

        if textless:
            raise CommandError(
                "These PDFs yield no extractable text and would publish as "
                "empty document pages:\n  "
                + "\n  ".join(textless)
                + "\n\nThere is no override. Remove them from their manifests "
                "and defer them to a later phase that has OCR."
            )
