"""Generates the three sample PDFs at image build time.

Run in the Docker builder stage only - ReportLab never reaches the runtime
image, and the PDFs are never committed to the repository. Every document
is unmistakably fictional: the practice body must never produce something
a user could mistake for a real decision from a real authority.
"""

import sys

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table

STYLES = getSampleStyleSheet()
BODY = STYLES["BodyText"]
H1 = STYLES["Heading1"]
H2 = STYLES["Heading2"]
BANNER = ParagraphStyle(
    "Banner",
    parent=BODY,
    textColor="#B00020",
    fontSize=11,
    leading=14,
    spaceAfter=10,
)
REDACTED = ParagraphStyle(
    "Redacted", parent=BODY, backColor="#111111", textColor="#111111"
)

BANNER_TEXT = (
    "<b>SPECIMEN — NOT A REAL DECISION.</b> This document was generated "
    "automatically by publicinformation.ie for practice purposes. The "
    "Practice Authority does not exist, the records described do not "
    "exist, and no real public body was contacted."
)


def _doc(path):
    return SimpleDocTemplate(
        path,
        pagesize=A4,
        leftMargin=25 * mm,
        rightMargin=25 * mm,
        topMargin=20 * mm,
        bottomMargin=20 * mm,
        title="Practice FOI document (specimen)",
    )


def decision_letter(path):
    story = [
        Paragraph(BANNER_TEXT, BANNER),
        Paragraph("Practice Authority (simulation)", H1),
        Paragraph("Freedom of Information Act 2014 — Decision", H2),
        Spacer(1, 6),
        Paragraph(
            "Dear Requester,<br/><br/>I refer to your request for records "
            "under the Freedom of Information Act 2014. I have identified "
            "four records within the scope of your request. My decision on "
            "each is set out in the attached schedule of records and "
            "summarised below.",
            BODY,
        ),
        Spacer(1, 8),
        Paragraph("Decision", H2),
        Paragraph(
            "<b>Record 1 — Granted.</b> Released in full.<br/>"
            "<b>Record 2 — Part-granted.</b> Released with redactions under "
            "<b>section 37(1)</b> (personal information relating to third "
            "parties).<br/>"
            "<b>Record 3 — Part-granted.</b> Released with redactions under "
            "<b>section 36(1)(b)</b> (commercially sensitive information).<br/>"
            "<b>Record 4 — Refused.</b> Withheld under <b>section 29(1)</b> "
            "(deliberations of an FOI body, the relevant decision not yet "
            "having been made).",
            BODY,
        ),
        Spacer(1, 8),
        Paragraph("Public interest", H2),
        Paragraph(
            "In respect of the records withheld under sections 36 and 29, I "
            "considered whether the public interest would on balance be "
            "better served by granting the request. I concluded that it "
            "would not, for the reasons set out in the schedule.",
            BODY,
        ),
        Spacer(1, 8),
        Paragraph("Your right to an internal review", H2),
        Paragraph(
            "If you are not happy with this decision you may seek an "
            "internal review under <b>section 21</b> of the Act. A request "
            "for internal review must be made within 4 weeks of the date of "
            "this letter. The review is carried out by a member of staff "
            "more senior than the original decision maker and a decision "
            "issues within 3 weeks.",
            BODY,
        ),
        Spacer(1, 8),
        Paragraph("Your right to appeal to the Information Commissioner", H2),
        Paragraph(
            "If you are not happy with the outcome of the internal review "
            "you may appeal to the Office of the Information Commissioner "
            "under <b>section 22</b> of the Act within 6 months. The OIC is "
            "an independent statutory body.",
            BODY,
        ),
        Spacer(1, 12),
        Paragraph(
            "Yours sincerely,<br/><br/>A. Decision-Maker<br/>FOI Unit<br/>"
            "Practice Authority (simulation)",
            BODY,
        ),
    ]
    _doc(path).build(story)


def schedule_of_records(path):
    rows = [
        ["No.", "Date", "Description", "Decision", "Section relied on"],
        [
            "1",
            "03/02/2026",
            "Internal briefing note on the fictional canal",
            "Granted",
            "—",
        ],
        [
            "2",
            "17/02/2026",
            "Email thread with local residents",
            "Part-granted",
            "s.37(1)",
        ],
        [
            "3",
            "02/03/2026",
            "Draft contract with a fictional contractor",
            "Part-granted",
            "s.36(1)(b)",
        ],
        [
            "4",
            "21/03/2026",
            "Submission to the fictional Management Board",
            "Refused",
            "s.29(1)",
        ],
    ]
    table = Table(rows, colWidths=[12 * mm, 24 * mm, 62 * mm, 26 * mm, 32 * mm])
    story = [
        Paragraph(BANNER_TEXT, BANNER),
        Paragraph("Schedule of Records", H1),
        Paragraph(
            "Records considered in response to your request under the "
            "Freedom of Information Act 2014.",
            BODY,
        ),
        Spacer(1, 8),
        table,
        Spacer(1, 10),
        Paragraph(
            "A schedule of records is required practice in Irish FOI "
            "decisions: it lets you see what was considered, not only what "
            "was released.",
            BODY,
        ),
    ]
    _doc(path).build(story)


def redacted_record(path):
    story = [
        Paragraph(BANNER_TEXT, BANNER),
        Paragraph("Record 2 — released with redactions", H1),
        Paragraph("Internal email thread (specimen)", H2),
        Spacer(1, 6),
        Paragraph(
            "From: Project Office<br/>To: Operations<br/>"
            "Subject: Fictional canal — resident correspondence",
            BODY,
        ),
        Spacer(1, 8),
        Paragraph(
            "We have now received twelve items of correspondence about the "
            "proposed works on the fictional canal.",
            BODY,
        ),
        Spacer(1, 4),
        Paragraph("[ REDACTED — section 37(1) ]", REDACTED),
        Paragraph(
            "<i>Redacted: the names, addresses and contact details of "
            "private individuals who wrote to us. Withheld under section "
            "37(1) — personal information relating to third parties.</i>",
            BODY,
        ),
        Spacer(1, 8),
        Paragraph(
            "The scheduling implications are set out below for the "
            "Board's consideration.",
            BODY,
        ),
        Spacer(1, 4),
        Paragraph("[ REDACTED — section 36(1)(b) ]", REDACTED),
        Paragraph(
            "<i>Redacted: unit pricing supplied in confidence by a "
            "tendering contractor. Withheld under section 36(1)(b) — "
            "commercially sensitive information.</i>",
            BODY,
        ),
        PageBreak(),
        Paragraph("How to read a redaction", H2),
        Paragraph(
            "In a real decision every redaction should be annotated with "
            "the section relied on, as above. If a record you receive has "
            "unexplained redactions, that is a reasonable thing to raise "
            "in an internal review.",
            BODY,
        ),
    ]
    _doc(path).build(story)


def main(out_dir):
    decision_letter(f"{out_dir}/decision-letter.pdf")
    schedule_of_records(f"{out_dir}/schedule-of-records.pdf")
    redacted_record(f"{out_dir}/redacted-record.pdf")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ".")
