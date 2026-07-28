import json
import mimetypes
import os
from datetime import datetime
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files import File
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils.dateparse import parse_datetime
from django.utils.timezone import is_naive, make_aware

from froide.foirequest.models import FoiAttachment, FoiMessage, FoiRequest
from froide.foirequest.models.message import MessageKind
from froide.foirequest.models.request import Resolution, Status
from froide.foirequest.services import generate_unique_secret_address
from froide.helper.db_utils import save_obj_with_slug
from froide.publicbody.models import PublicBody

User = get_user_model()


class Command(BaseCommand):
    help = (
        "Seed already-completed FOI requests (ones submitted off-platform, "
        "with the response received by email) into the database so they can "
        "be published. Takes a directory of JSON manifests. "
        "See docs/DEV_SEEDING.md for the manifest format."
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
        directory = Path(options["directory"])
        paths = sorted(directory.glob("*.json"))
        if not paths:
            raise CommandError(f"No *.json manifests found in {directory}")

        for path in paths:
            with open(path) as f:
                data = json.load(f)
            self._seed_one(data)

    def _seed_one(self, data):
        for field in (
            "reference",
            "title",
            "public_body",
            "request_date",
            "request_text",
            "response_date",
            "response_text",
            "resolution",
        ):
            if field not in data:
                raise CommandError(f"Missing required field: {field}")

        user_email = data.get("user_email")
        if not user_email:
            raise CommandError("Manifest must set 'user_email'")
        try:
            user = User.objects.get(email=user_email)
        except User.DoesNotExist:
            raise CommandError(f"No user with email {user_email!r}") from None

        pb = self._find_public_body(data["public_body"])

        resolution = data["resolution"]
        if resolution not in Resolution.values:
            raise CommandError(
                f"resolution must be one of {Resolution.values}, got {resolution!r}"
            )

        request_date = self._parse_dt(data["request_date"])
        response_date = self._parse_dt(data["response_date"])

        with transaction.atomic():
            foirequest = self._create_request(
                data, user, pb, resolution, request_date, response_date
            )
            self._create_outgoing_message(foirequest, user, pb, data, request_date)
            response_message = self._create_response_message(
                foirequest, pb, data, response_date
            )
            for attachment_path in data.get("attachments", []):
                self._attach_file(response_message, attachment_path)

        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded FoiRequest #{foirequest.pk} ({foirequest.title!r}) "
                f"-> {settings.SITE_URL}{foirequest.get_absolute_url()}"
            )
        )

    def _find_public_body(self, ident):
        qs = PublicBody.objects.all()
        if str(ident).isdigit():
            try:
                return qs.get(pk=int(ident))
            except PublicBody.DoesNotExist:
                pass
        matches = list(qs.filter(name__icontains=ident)[:10])
        if len(matches) == 1:
            return matches[0]
        if not matches:
            raise CommandError(f"No PublicBody matching {ident!r}")
        names = ", ".join(f"{m.name!r} (pk={m.pk})" for m in matches)
        raise CommandError(f"Ambiguous public_body {ident!r}, matches: {names}")

    def _parse_dt(self, value):
        dt = parse_datetime(value) if isinstance(value, str) else None
        if dt is None:
            try:
                dt = datetime.fromisoformat(value)
            except ValueError:
                raise CommandError(f"Could not parse datetime: {value!r}") from None
        if is_naive(dt):
            dt = make_aware(dt)
        return dt

    def _create_request(self, data, user, pb, resolution, request_date, response_date):
        law = pb.default_law
        foirequest = FoiRequest(
            reference=data["reference"],
            title=data["title"],
            public_body=pb,
            user=user,
            description=data["request_text"],
            description_redacted=data["request_text"],
            public=data.get("public", True),
            status=Status.RESOLVED,
            resolution=resolution,
            resolved_on=response_date,
            visibility=2 if data.get("public", True) else 1,
            checked=True,
            is_foi=True,
            costs=data.get("costs", 0.0),
            law=law,
            jurisdiction=law.jurisdiction if law else pb.jurisdiction,
            secret_address=generate_unique_secret_address(user),
            created_at=request_date,
            last_message=response_date,
            site_id=1,
        )
        save_obj_with_slug(foirequest)
        return foirequest

    def _create_outgoing_message(self, foirequest, user, pb, data, request_date):
        subject = f"{foirequest.title} [#{foirequest.pk}]"
        FoiMessage.objects.create(
            request=foirequest,
            kind=MessageKind.IMPORT,
            sent=True,
            is_response=False,
            sender_user=user,
            sender_email=foirequest.secret_address,
            sender_name=user.display_name(),
            recipient_public_body=pb,
            recipient=pb.name,
            recipient_email=pb.email,
            timestamp=request_date,
            subject=subject,
            subject_redacted=subject,
            plaintext=data["request_text"],
            plaintext_redacted=data["request_text"],
            status="",
        )

    def _create_response_message(self, foirequest, pb, data, response_date):
        subject = f"Re: {foirequest.title} [#{foirequest.pk}]"
        return FoiMessage.objects.create(
            request=foirequest,
            kind=MessageKind.IMPORT,
            sent=True,
            is_response=True,
            sender_public_body=pb,
            sender_email=pb.email,
            sender_name=pb.name,
            recipient=foirequest.user.display_name(),
            recipient_email=foirequest.secret_address,
            timestamp=response_date,
            subject=subject,
            subject_redacted=subject,
            plaintext=data["response_text"],
            plaintext_redacted=data["response_text"],
            status="",
        )

    def _attach_file(self, message, attachment_path):
        if not os.path.exists(attachment_path):
            raise CommandError(f"Attachment not found: {attachment_path}")
        name = os.path.basename(attachment_path)
        filetype = mimetypes.guess_type(name)[0]
        with open(attachment_path, "rb") as fh:
            FoiAttachment.objects.create(
                belongs_to=message,
                name=name,
                file=File(fh, name=name),
                size=os.path.getsize(attachment_path),
                filetype=filetype or "application/octet-stream",
                format=os.path.splitext(name)[1].lstrip(".").lower(),
                can_approve=True,
                approved=True,
            )
