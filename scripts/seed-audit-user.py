#!/usr/bin/env python
"""Dev-only seeder for the mobile audit user.

Creates (or resets) a non-staff user `audit@example.com` with realistic
content for the authenticated mobile audit: a practice-authority request
holding a two-message thread, a completed public request, a draft, and a
followed request.

Refuses to run unless DEBUG is true and FOI real body sending is disabled.

Usage (from repo root):
    DJANGO_SETTINGS_MODULE=froide.settings DJANGO_CONFIGURATION=Dev \\
      python scripts/seed-audit-user.py
"""

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "froide.settings")
os.environ.setdefault("DJANGO_CONFIGURATION", "Dev")

import django  # noqa: E402

django.setup()

from datetime import timedelta  # noqa: E402

from django.conf import settings  # noqa: E402
from django.utils import timezone  # noqa: E402

if not settings.DEBUG:
    print("Refusing to run: DEBUG is False.", file=sys.stderr)
    sys.exit(1)
if getattr(settings, "FOI_REAL_BODY_SENDING_ENABLED", False):
    print("Refusing to run: FOI_REAL_BODY_SENDING_ENABLED is True.", file=sys.stderr)
    sys.exit(1)

from django.contrib.auth import get_user_model  # noqa: E402
from django.core.management import call_command  # noqa: E402

from froide.foirequest.models import FoiMessage, FoiRequest, RequestDraft  # noqa: E402
from froide.foirequestfollower.models import FoiRequestFollower  # noqa: E402
from froide.practice.constants import PRACTICE_BODY_SLUG  # noqa: E402
from froide.publicbody.models import PublicBody  # noqa: E402

User = get_user_model()

# Ensure the practice authority exists.
try:
    PublicBody.objects.get(slug=PRACTICE_BODY_SLUG)
except PublicBody.DoesNotExist:
    print("Practice body missing; seeding it first.")
    call_command("seed_practice_body")

practice_body = PublicBody.objects.get(slug=PRACTICE_BODY_SLUG)

# Requests made through the normal flow always carry dates; views rely on them
# (e.g. the make-request wizard reads the oldest request's created_at year).
NOW = timezone.now()


def request_dates(days_ago, resolved=False):
    created = NOW - timedelta(days=days_ago)
    dates = {
        "created_at": created,
        "last_message": created + timedelta(days=1),
        "due_date": created + timedelta(days=28),
    }
    if resolved:
        dates["resolved_on"] = created + timedelta(days=10)
    return dates


# Idempotent: remove previous audit-user objects.
user, _ = User.objects.get_or_create(
    email="audit@example.com",
    defaults={"username": "audit", "first_name": "Audit", "last_name": "User"},
)
user.username = "audit"
user.first_name = "Audit"
user.last_name = "User"
user.is_staff = False
user.is_active = True
user.set_password("auditpassword")
user.save()

# Clean up prior objects owned by this user, plus the seeder's own namespaced
# requests (FoiRequest.user is SET_NULL, so orphans can outlive their owner).
AUDIT_SLUGS = [
    "audit-practice-request",
    "audit-completed-request",
    "audit-followed-request",
]
FoiRequest.objects.filter(user=user).delete()
FoiRequest.objects.filter(slug__in=AUDIT_SLUGS).delete()
RequestDraft.objects.filter(user=user).delete()
FoiRequestFollower.objects.filter(user=user).delete()

# 1. Practice-authority request with a two-message thread (private).
req = FoiRequest.objects.create(
    title="Audit practice request",
    slug="audit-practice-request",
    description="Please send me the practice decision letter.",
    public_body=practice_body,
    user=user,
    public=False,
    status="awaiting_response",
    visibility=2,
    jurisdiction=practice_body.jurisdiction,
    law=practice_body.default_law,
    site_id=1,
    secret_address="audit.audit@example.com",
    **request_dates(5),
)
FoiMessage.objects.create(
    request=req,
    sent=True,
    is_response=False,
    sender_user=user,
    sender_email=user.email,
    sender_name=user.get_full_name(),
    recipient="Practice Authority",
    recipient_email=practice_body.email,
    subject="Audit practice request",
    plaintext="Please send me the practice decision letter.",
    timestamp=NOW - timedelta(days=5),
)
FoiMessage.objects.create(
    request=req,
    sent=True,
    is_response=True,
    sender_public_body=practice_body,
    sender_email=practice_body.email,
    sender_name=practice_body.name,
    recipient=user.get_full_name(),
    recipient_email=user.email,
    subject="Re: Audit practice request",
    plaintext="Here is the practice decision letter.",
    timestamp=NOW - timedelta(days=4),
)

# 2. Completed public request. Every seeded request names the practice
# authority, never a real public body.
completed = FoiRequest.objects.create(
    title="Audit completed request",
    slug="audit-completed-request",
    description="A completed public request.",
    public_body=practice_body,
    user=user,
    public=True,
    status="resolved",
    resolution="successful",
    visibility=2,
    jurisdiction=practice_body.jurisdiction,
    law=practice_body.default_law,
    site_id=1,
    secret_address="audit.completed@example.com",
    **request_dates(40, resolved=True),
)

# 3. Draft.
RequestDraft.objects.create(
    user=user,
    subject="Audit draft request",
    body="Draft body for the audit.",
    public=True,
)

# 4. Followed request: a public request by someone else.
# Replace the namespaced owner (cascades to its requests) so reruns are clean.
User.objects.filter(email="auditowner@example.com").delete()
owner = User(
    username="auditowner",
    email="auditowner@example.com",
    first_name="Audit",
    last_name="Owner",
    is_active=True,
)
owner.set_unusable_password()
owner.save()
followed_req = FoiRequest.objects.create(
    title="Audit followed request",
    slug="audit-followed-request",
    description="A request the audit user follows.",
    public_body=practice_body,
    user=owner,
    public=True,
    status="awaiting_response",
    visibility=2,
    jurisdiction=practice_body.jurisdiction,
    law=practice_body.default_law,
    site_id=1,
    secret_address="auditowner.followed@example.com",
    **request_dates(3),
)
FoiRequestFollower.objects.create(
    user=user, content_object=followed_req, confirmed=True
)

print("Seeded audit user: audit@example.com (password: auditpassword)")
print("  practice request slug:", req.slug)
print("  completed request slug:", completed.slug)
print("  followed request slug:", followed_req.slug)
