from django.core.management.base import BaseCommand

from froide.publicbody.models import FoiLaw, Jurisdiction, PublicBody

# The single national FOI law. Created here with a fixed id; referenced by
# seed_public_bodies to attach it to county-jurisdiction bodies.
NATIONAL_LAW_ID = 1

REFUSAL_REASONS = "\n".join(
    [
        "Section 15(1)(a): Record does not exist or cannot be found",
        "Section 15(1)(i): Request would cause an unreasonable administrative burden",
        "Section 28: Personal information relating to third parties",
        "Section 29: Deliberations of a public body (until a decision is made)",
        "Section 30: Functions and negotiations of a public body",
        "Section 31: Parliamentary, court and certain other matters",
        "Section 32: Law enforcement, security and public safety",
        "Section 33: Security, defence and international relations",
        "Section 35: Information given in confidence",
        "Section 36: Commercially sensitive information",
    ]
)

LEGAL_TEXT = (
    "The Freedom of Information Act 2014 gives everyone the right to access "
    "records held by FOI bodies, subject to certain exemptions. A decision "
    "must issue within 20 working days, extendable by up to a further 20 "
    "working days in specified circumstances. A requester who is unhappy "
    "with a decision can ask the public body for an internal review, and "
    "if still unhappy, can appeal to the Office of the Information "
    "Commissioner (OIC), an independent statutory body."
)

REQUEST_NOTE = (
    "There is no fee for making an FOI request. Fees may apply for "
    "internal reviews and for the search, retrieval and copying of "
    "records — see the scale of fees for current rates."
)


class Command(BaseCommand):
    help = "Seeds the Ireland jurisdiction, OIC mediator body, and FOI Act 2014 law"

    def handle(self, *args, **options):
        jurisdiction, created = Jurisdiction.objects.get_or_create(
            slug="ireland",
            defaults={"name": "Ireland", "description": "Republic of Ireland"},
        )
        if created:
            self.stdout.write("Created jurisdiction: Ireland")

        oic, created = PublicBody.objects.get_or_create(
            slug="office-of-the-information-commissioner",
            defaults={
                "name": "Office of the Information Commissioner",
                "jurisdiction": jurisdiction,
                "url": "https://www.oic.ie/",
                # Intentionally non-deliverable placeholder (RFC 2606 reserved
                # .invalid domain): the OIC is FoiLaw.mediator, so this address
                # receives real mail whenever anyone escalates a request in
                # dev/test. Never point this at the OIC's real address here;
                # production deployments needing genuine OIC escalation
                # delivery should set the real address via the admin (or a
                # future production-specific override) instead.
                "email": "oic-mediator@example.invalid",
                "confirmed": True,
                "request_note": (
                    "The OIC hears appeals against FOI decisions; it is not "
                    "itself an FOI body to send original requests to."
                ),
            },
        )
        if created:
            self.stdout.write(
                "Created public body: Office of the Information Commissioner"
            )

        if not FoiLaw.objects.filter(id=NATIONAL_LAW_ID).exists():
            FoiLaw.objects.create(
                id=NATIONAL_LAW_ID,
                name="Freedom of Information Act 2014",
                slug="freedom-of-information-act-2014",
                description="Ireland's Freedom of Information Act 2014",
                long_description=LEGAL_TEXT,
                legal_text=LEGAL_TEXT,
                request_note=REQUEST_NOTE,
                letter_start="Dear Sir or Madam,",
                letter_end=(
                    "I am making this request under the Freedom of "
                    "Information Act 2014.\n\nYours faithfully,"
                ),
                refusal_reasons=REFUSAL_REASONS,
                overdue_reply=(
                    "This request is now overdue a response under the "
                    "Freedom of Information Act 2014."
                ),
                jurisdiction=jurisdiction,
                priority=3,
                url="https://www.irishstatutebook.ie/eli/2014/act/30/enacted/en/html",
                scale_of_fees="https://www.oic.ie/making-a-foi-request/fees/",
                max_response_time=20,
                max_response_time_unit="working_day",
                mediator=oic,
                email_only=False,
                requires_signature=False,
            )
            self.stdout.write("Created law: Freedom of Information Act 2014 (id=1)")
        else:
            self.stdout.write("Law id=1 already exists, skipping")
