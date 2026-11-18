import hashlib
import hmac
import json
import logging

from django.conf import settings
from django.http import HttpResponse, JsonResponse
from django.utils.crypto import constant_time_compare
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from froide.foirequest.foi_mail import create_deferred
from froide.foirequest.tasks import process_mail

from .classification import is_spam_classified
from .practice_forward import forward_to_practice_responder, is_practice_recipient
from .transform import build_mail_bytes_from_payload

logger = logging.getLogger(__name__)

# The mail gateway's maxPayloadBytes is 19 MiB, so this endpoint must accept
# up to 20 MiB. The global DATA_UPLOAD_MAX_MEMORY_SIZE (Django default 2.5 MiB)
# is deliberately not raised: Froide derives its tus upload chunk size from it,
# and raising it would let every POST on the site buffer that much in memory.
MAX_WEBHOOK_BODY_BYTES = 20 * 1024 * 1024


def _is_smoketest_recipient(recipient):
    local_part = recipient.rpartition("@")[0]
    return local_part.lower().split("+", 1)[0] == "smoketest"


def _signature_valid(request, raw):
    secret = settings.EMAILCONNECT_WEBHOOK_SIGNING_SECRET
    signature = request.headers.get("X-Webhook-Signature", "")
    if not secret or not signature:
        return False
    expected = hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected.encode(), signature.strip().lower().encode())


def _token_valid(request):
    configured = settings.EMAILCONNECT_WEBHOOK_TOKEN
    token = request.GET.get("token")
    return bool(configured) and bool(token) and constant_time_compare(token, configured)


def _is_authenticated(request, raw):
    return _signature_valid(request, raw) or _token_valid(request)


@csrf_exempt
@require_POST
def emailconnect_webhook(request):
    # Never touch request.body: Django enforces DATA_UPLOAD_MAX_MEMORY_SIZE
    # (2.5 MiB) on it. Read the stream directly, apply our own cap, and verify
    # the signature over exactly these raw bytes before any JSON parsing.
    raw = request.read(MAX_WEBHOOK_BODY_BYTES + 1)
    if len(raw) > MAX_WEBHOOK_BODY_BYTES:
        logger.warning(
            "emailconnect webhook: rejected body over %d bytes", MAX_WEBHOOK_BODY_BYTES
        )
        return HttpResponse(status=413)

    # Authentication happens before the body is parsed or any recipient
    # short-circuit (smoketest, practice) runs. The gateway signs the raw
    # request body: X-Webhook-Signature = hex(HMAC-SHA256(secret, body)).
    # During the cutover a correct ?token= query parameter is also accepted.
    # An empty setting never authenticates. Nothing secret is ever logged.
    if not _is_authenticated(request, raw):
        logger.warning("emailconnect webhook: rejected unauthenticated request")
        return HttpResponse(status=403)

    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        logger.warning("emailconnect webhook: rejected request with invalid JSON body")
        return HttpResponse(status=401)

    if payload.get("type") == "webhook_verification":
        # Echo the nonce back; never log it.
        return JsonResponse({"verification_token": payload.get("verification_token")})

    if "message" not in payload:
        logger.info(
            "emailconnect webhook: ignoring payload with no message: %r",
            payload.get("type"),
        )
        return JsonResponse({"status": "ignored"})

    recipient = ((payload.get("message") or {}).get("recipient") or {}).get(
        "email"
    ) or ""
    if is_practice_recipient(recipient):
        forward_to_practice_responder(payload)
        return JsonResponse({"status": "ok"})

    if _is_smoketest_recipient(recipient):
        # The mail gateway sends a smoke mail after each deploy; acknowledge
        # it without storing anything (it would otherwise become a
        # DeferredMessage every time).
        return JsonResponse({"status": "ok", "smoke": True})

    mail_bytes = build_mail_bytes_from_payload(payload)

    if is_spam_classified(payload):
        recipient = (payload.get("message") or {}).get("recipient") or {}
        sender = (payload.get("message") or {}).get("sender") or {}
        create_deferred(
            recipient.get("email") or "",
            mail_bytes,
            spam=True,
            sender_email=sender.get("email"),
        )
        return JsonResponse({"status": "ok"})

    process_mail.delay(mail_bytes)

    return JsonResponse({"status": "ok"})
