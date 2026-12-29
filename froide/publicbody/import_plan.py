"""Safety checks and change report for the seed_public_bodies command.

Nothing here writes to the database. ``read_rows`` checks the file on its own;
``ImportPlan`` compares it with the app and says what an import would do.
"""

import csv
from collections import Counter, defaultdict

from django.core.exceptions import ValidationError
from django.core.management.base import CommandError
from django.core.validators import validate_email

from froide.practice.predicates import is_practice_body

from .models import PublicBody

TYPE_TO_CLASSIFICATION = {
    "department": ("Government Department", "government-department"),
    "local_authority": ("Local Authority", "local-authority"),
    "public_body": ("Public Body", "public-body"),
}

# CSO/crawl-status fields kept for future disclosure-log linking and data
# provenance, but not modelled as first-class PublicBody fields yet.
EXTRA_DATA_FIELDS = [
    "foi_scope",
    "parent_id",
    "parent_name",
    "government_department",
    "sector",
    "legal_status",
    "nace_code",
    "nace_section",
    "nace_division",
    "nace_group",
    "nace_class",
    "nace_class_name",
    "cro",
    "data_vintage",
    "aegis",
    "legal_entity_type",
]

REQUIRED_COLUMNS = [
    "id",
    "slug",
    "name",
    "type",
    "website",
    "foi_subject",
    "contact_email",
    "foi_email_email",
    "foi_email_verified",
    "government_department_id",
    "nace_section_name",
    "is_commercial",
    "is_financial",
    *EXTRA_DATA_FIELDS,
]


def select_email(row):
    if row["foi_email_verified"] == "true" and row["foi_email_email"]:
        return row["foi_email_email"]
    return row["contact_email"]


# Scraped addresses can have page text stuck to the end (foi@example.ieaddress),
# which is still valid syntax. A list of every top-level domain would not catch
# them all: ".how", for one, is real. Extend when needed.
EMAIL_ENDINGS = (".ie", ".com", ".org", ".net", ".eu")


def is_broken_email(email):
    try:
        validate_email(email)
    except ValidationError:
        return True
    return not email.lower().endswith(EMAIL_ENDINGS)


def is_importable(row):
    return row["foi_subject"] == "true" and row["type"] in TYPE_TO_CLASSIFICATION


def read_rows(path):
    """Read the CSV, refusing a file that is incomplete or ambiguous."""
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        missing = [c for c in REQUIRED_COLUMNS if c not in (reader.fieldnames or [])]
        if missing:
            raise CommandError(f"The CSV has no column {', '.join(missing)}.")
        rows = []
        for row in reader:
            # DictReader fills a short row with None and puts the surplus of a
            # long one under the key None.
            if None in row or None in row.values():
                raise CommandError(
                    f"The CSV row at line {reader.line_num} has the wrong number "
                    f"of fields; the file may be cut short."
                )
            rows.append(row)

    for column in ("id", "slug"):
        counts = Counter(row[column].strip() for row in rows)
        if blank := counts.pop("", 0):
            raise CommandError(f"The CSV has {blank} row(s) with no {column}.")
        duplicates = [value for value, count in counts.items() if count > 1]
        if duplicates:
            raise CommandError(
                f"The CSV has a duplicate {column}: {', '.join(duplicates)}."
            )
    return rows


def show_email(email):
    return email or "(none)"


class ImportPlan:
    """What importing ``rows`` would change in the app."""

    def __init__(self, rows, keep_email=()):
        self.rows = [row for row in rows if is_importable(row)]
        self.csv_emails = sum(bool(select_email(row)) for row in self.rows)
        self.broken_emails = [
            (row["slug"], select_email(row))
            for row in self.rows
            if row["slug"] not in keep_email
            and select_email(row)
            and is_broken_email(select_email(row))
        ]
        self.created = []  # (slug, email)
        self.adopted = {}  # pk of a hand-made body -> CSV row
        self.changed = []  # (slug, old email, new email)
        self.cleared = []
        self.kept = []
        self.not_foi = []  # (body, reason)

        bodies = list(PublicBody.non_filtered_objects.order_by("slug"))
        matched = self._match(bodies)
        matched_pks = {body.pk for body in matched.values()}
        from_csv = [b for b in bodies if b.source_reference or b.pk in matched_pks]
        self.app_bodies = len(from_csv)
        self.app_emails = sum(bool(body.email) for body in from_csv)

        for row in self.rows:
            self._compare(row, matched.get(row["id"]), keep_email)

        types_by_foi_id = {
            row["id"]: row["type"] for row in rows if row["foi_subject"] == "true"
        }
        csv_ids = {row["id"] for row in rows}
        for body in bodies:
            if body.pk in matched_pks or is_practice_body(body):
                continue
            if not body.source_reference:
                reason = "made by hand, no CSV id"
            elif body.source_reference in types_by_foi_id:
                body_type = types_by_foi_id[body.source_reference]
                reason = f"unrecognized type {body_type!r} in the CSV"
            elif body.source_reference in csv_ids:
                reason = "not FOI-subject in the CSV"
            else:
                reason = "not in the CSV"
            self.not_foi.append((body, reason))
        self.lost_bodies = sum(bool(b.source_reference) for b, _ in self.not_foi)

    def _match(self, bodies):
        """Map each row's id to its body: the one carrying the id, or a
        hand-made one with the row's slug. Anything ambiguous needs a person."""
        by_reference = defaultdict(set)
        by_slug = defaultdict(set)
        for body in bodies:
            by_slug[body.slug].add(body)
            if body.source_reference:
                by_reference[body.source_reference].add(body)

        matched = {}
        conflicts = []
        for row in self.rows:
            candidates = by_reference[row["id"]] | by_slug[row["slug"]]
            if not candidates:
                continue
            body = next(iter(candidates))
            other_id = body.source_reference and body.source_reference != row["id"]
            if len(candidates) > 1 or other_id:
                pks = ", ".join(str(pk) for pk in sorted(b.pk for b in candidates))
                conflicts.append(f"{row['slug']} (body {pks})")
                continue
            matched[row["id"]] = body
            if not body.source_reference:
                self.adopted[body.pk] = row
        if conflicts:
            raise CommandError(
                "These slugs are already used in the app by another body, or by "
                f"more than one: {'; '.join(conflicts)}. Nothing is merged or "
                "deleted automatically: sort them out in the admin (action "
                '"Replace public bodies with..."), then run the import again.'
            )
        return matched

    def _compare(self, row, body, keep_email):
        slug = row["slug"]
        new = select_email(row).lower()  # as CSVImporter stores it
        if body is None:
            self.created.append((slug, "" if slug in keep_email else new))
        elif body.email == new:
            return
        elif slug in keep_email:
            self.kept.append((slug, body.email, new))
        elif new:
            self.changed.append((slug, body.email, new))
        else:
            self.cleared.append((slug, body.email, new))

    def check(self, max_body_drop, max_email_drop, max_email_changes):
        """Refuse an import that writes a broken email, changes too many
        existing ones, or loses too much of what the app has.

        Counts losses, not the net difference, so new bodies or addresses
        cannot hide missing ones.
        """
        problems = []
        if self.broken_emails:
            listed = "; ".join(f"{slug}: {e!r}" for slug, e in self.broken_emails)
            problems.append(
                f"{len(self.broken_emails)} broken email(s) in the CSV: {listed}."
            )
        replaced = sum(bool(old) for _, old, _ in self.changed)
        if replaced > max_email_changes:
            problems.append(
                f"{replaced} existing emails would change; the limit is "
                f"{max_email_changes} (--max-email-changes)."
            )
        for lost, total, limit, what, option in (
            (
                self.lost_bodies,
                self.app_bodies,
                max_body_drop,
                "FOI bodies in the app are no longer FOI-subject in the CSV",
                "--max-body-drop",
            ),
            (
                len(self.cleared),
                self.app_emails,
                max_email_drop,
                "emails in the app would be cleared",
                "--max-email-drop",
            ),
        ):
            if lost * 100 > limit * total:
                problems.append(
                    f"{lost} of {total} {what}; the limit is {limit:g}% ({option})."
                )
        if problems:
            raise CommandError("Import stopped. " + " ".join(problems))

    def email_report(self):
        def changes(entries):
            return [f"{s}: {show_email(o)} -> {show_email(n)}" for s, o, n in entries]

        return self._sections(
            ("Emails changed", changes(self.changed)),
            ("Emails cleared", changes(self.cleared)),
        )

    def report(self):
        return "\n".join(
            [
                f"FOI bodies in the CSV: {len(self.rows)} "
                f"({self.csv_emails} with an email)",
                f"Bodies in the app from the CSV: {self.app_bodies} "
                f"({self.app_emails} with an email)",
                self._sections(
                    (
                        "Bodies to create",
                        [f"{slug}: {show_email(e)}" for slug, e in self.created],
                    ),
                    (
                        "Hand-made bodies to link to their CSV row",
                        [row["slug"] for row in self.adopted.values()],
                    ),
                ),
                self.email_report(),
                self._sections(
                    (
                        "Emails kept by --keep-email",
                        [
                            f"{slug}: keeps {show_email(old)}, "
                            f"the CSV has {show_email(new)}"
                            for slug, old, new in self.kept
                        ],
                    ),
                    (
                        "In the app but not an FOI body in the CSV (left alone)",
                        [f"{body.slug} ({why})" for body, why in self.not_foi],
                    ),
                ),
            ]
        )

    @staticmethod
    def _sections(*sections):
        lines = []
        for title, entries in sections:
            lines.append(f"{title}: {len(entries)}")
            lines.extend(f"  {entry}" for entry in entries)
        return "\n".join(lines)
