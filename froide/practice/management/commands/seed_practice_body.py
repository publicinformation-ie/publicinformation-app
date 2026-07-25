from django.core.management.base import BaseCommand, CommandError

from froide.practice.constants import (
    PRACTICE_BODY_EMAIL,
    PRACTICE_BODY_SLUG,
    PRACTICE_MARKER_KEY,
)
from froide.publicbody.models import Jurisdiction, PublicBody

NAME = "Practice Authority (simulation — not a real public body)"

REQUEST_NOTE = (
    "This is a practice authority. It exists so you can send a complete "
    "FOI request and see a realistic response before you spend a real "
    "request on a real body. No real public body receives anything you "
    "send here, and nothing you send here is published on this website. "
    "The reply is generated automatically and arrives within a few "
    "minutes."
)

DESCRIPTION = (
    "A simulated Irish public body used for practice requests. Requests "
    "sent here are answered automatically with a fictional decision "
    "letter, schedule of records and redacted record, so you can learn "
    "the shape of an FOI decision without contacting a real authority."
)


class Command(BaseCommand):
    help = "Seeds the practice public body used by the /practice/ entry point"

    def handle(self, *args, **options):
        try:
            jurisdiction = Jurisdiction.objects.get(slug="ireland")
        except Jurisdiction.DoesNotExist:
            raise CommandError(
                "Ireland jurisdiction not found. Run seed_ireland_law first."
            ) from None

        body, created = PublicBody._base_manager.get_or_create(
            slug=PRACTICE_BODY_SLUG,
            defaults={
                "name": NAME,
                "jurisdiction": jurisdiction,
                "email": PRACTICE_BODY_EMAIL,
                # PublicBodyManager.get_queryset() filters confirmed=True;
                # confirmed=False would remove this body from the request
                # flow altogether, not merely from public listings. The
                # practice body is kept out of listings by the
                # extra_data marker below, never by confirmed.
                "confirmed": True,
                "description": DESCRIPTION,
                "request_note": REQUEST_NOTE,
                "extra_data": {PRACTICE_MARKER_KEY: True},
                "site_id": 1,
            },
        )

        if created:
            self.stdout.write(f"Created practice public body: {NAME}")
        else:
            self.stdout.write(
                f"Practice public body already exists (pk={body.pk}), skipping"
            )
