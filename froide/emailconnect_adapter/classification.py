from email.message import EmailMessage

# Populated from docs/superpowers/spikes/phase4-email-robustness/RESULTS.md.
# Update these sets — do not guess new values — if emailconnect.eu's
# classification.type vocabulary is found to differ.
AUTOREPLY_CLASSIFICATION_TYPES = frozenset({"autoresponder"})
BOUNCE_CLASSIFICATION_TYPES = frozenset({"bounce"})
SPAM_CLASSIFICATION_TYPES = frozenset({"spam"})


def annotate_headers_from_classification(
    email_msg: EmailMessage, payload: dict
) -> None:
    """Synthesize the minimal headers Froide's own detectors look for.

    Froide's ``detect_auto_reply``/``get_bounce_info`` (froide/helper/email_utils.py)
    inspect real MIME headers that emailconnect.eu never forwards (confirmed in
    Spike 1a). Rather than reimplement detection, we translate emailconnect's own
    ``classification.type`` signal into the specific headers Froide already checks,
    so the rest of the pipeline (tagging, content_hidden, ProblemReport) runs
    unmodified.
    """
    classification = (payload.get("classification") or {}).get("type")
    if classification in AUTOREPLY_CLASSIFICATION_TYPES:
        email_msg["Auto-Submitted"] = "auto-replied"
    elif classification in BOUNCE_CLASSIFICATION_TYPES:
        # froide.helper.email_utils.find_bounce_status reads this via the
        # "Status" entry in BOUNCE_HEADERS and parses it with SMTP_EXTENDED_STATUS_RE.
        email_msg["Status"] = "5.1.1"


def is_spam_classified(payload: dict) -> bool:
    classification = (payload.get("classification") or {}).get("type")
    return classification in SPAM_CLASSIFICATION_TYPES
