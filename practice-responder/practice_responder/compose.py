"""Builds the two staged replies.

Stage 1 acknowledges receipt; stage 2 is the decision. Between them they
teach the shape of a real Irish FOI journey without the four-week wait.
"""

import os
from email.message import EmailMessage

DOCUMENT_FILENAMES = (
    "decision-letter.pdf",
    "schedule-of-records.pdf",
    "redacted-record.pdf",
)

ACK_BODY = """\
Dear Requester,

I acknowledge receipt of your request for records under the Freedom of
Information Act 2014.

*** This is a PRACTICE reply. The Practice Authority is not a real public
body, and no real authority has received your request. This message was
generated automatically by publicinformation.ie so you can see what an FOI
acknowledgement looks like. ***

A real Irish public body must acknowledge your request within 2 weeks and
issue a decision within 20 working days of receiving it. For this practice
request, the decision will follow in about {minutes} minutes.

Yours sincerely,

FOI Unit
Practice Authority (simulation)
"""

DECISION_BODY = """\
Dear Requester,

I refer to your request for records under the Freedom of Information Act 2014,
which I acknowledged earlier.

*** This is a PRACTICE reply. The Practice Authority is not a real public
body, and every record and decision described below is fictional. ***

I have now made a decision on your request. Three documents are attached:

  1. Decision letter - the formal decision, record by record, with the
     sections of the FOI Act 2014 relied on for anything withheld.
  2. Schedule of records - the list of records considered, each marked
     granted, part-granted or refused.
  3. Redacted record - one of the released records, with the redactions
     annotated so you can see which exemption applies where.

Your rights of appeal
---------------------
If you are unhappy with this decision you may seek an internal review by
writing to this body within 4 weeks. An internal review is carried out by
a more senior member of staff and a decision issues within 3 weeks.

If you are unhappy with the outcome of the internal review, you may appeal
to the Office of the Information Commissioner within 6 months.

Yours sincerely,

FOI Unit
Practice Authority (simulation)
"""


def reply_subject(subject: str) -> str:
    if subject.lower().startswith("re:"):
        return subject
    return f"Re: {subject}"


def build_acknowledgement(
    mail, *, from_address: str, decision_delay_seconds: int
) -> EmailMessage:
    """Stage 1, sent inline from the request handler.

    Addressed to the request's secret address. Froide matches inbound mail
    on the recipient, so no In-Reply-To/References manipulation is needed
    for this to thread onto the right request.
    """
    message = EmailMessage()
    message["From"] = from_address
    message["To"] = mail.sender
    message["Subject"] = reply_subject(mail.subject)
    message.set_content(
        ACK_BODY.format(minutes=max(1, round(decision_delay_seconds / 60)))
    )
    return message


def build_decision(
    *, reply_to: str, subject: str, from_address: str, documents_dir: str
) -> EmailMessage:
    """Stage 2, sent by the ticker once send_after has passed."""
    message = EmailMessage()
    message["From"] = from_address
    message["To"] = reply_to
    message["Subject"] = reply_subject(subject)
    message.set_content(DECISION_BODY)

    for filename in DOCUMENT_FILENAMES:
        path = os.path.join(documents_dir, filename)
        # Fail loudly: a decision letter with no records attached is worse
        # than no decision letter, because it looks like it worked.
        with open(path, "rb") as handle:
            message.add_attachment(
                handle.read(),
                maintype="application",
                subtype="pdf",
                filename=filename,
            )

    return message
