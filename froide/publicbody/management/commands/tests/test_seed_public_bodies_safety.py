"""Dry run, safety checks, atomicity and alerts of seed_public_bodies."""

import csv
from io import StringIO

from django.core import mail
from django.core.management import CommandError, call_command
from django.test import override_settings

import pytest

from froide.publicbody.csv_import import CSVImporter
from froide.publicbody.models import Category, Classification, Jurisdiction, PublicBody

from .test_seed_public_bodies import CSV_FIELDS, User, make_row, write_csv

BASE = "https://data.publicinformation.ie/body/"


def body_row(slug, **overrides):
    values = {
        "id": BASE + slug,
        "name": slug.replace("-", " ").title(),
        "type": "public_body",
        "slug": slug,
        "foi_subject": "true",
        "nace_section_name": "Education",
        "contact_email": f"foi@{slug}.example.com",
    }
    return make_row(**{**values, **overrides})


def body_rows(count):
    return [body_row(f"body-{i}") for i in range(count)]


@pytest.fixture
def seed(db, tmp_path):
    User.objects.create_user(username="test_user", email="test@example.com")
    Jurisdiction.objects.create(slug="ireland", name="Ireland")

    def run(rows, *args):
        path = tmp_path / "public-bodies.csv"
        write_csv(path, rows)
        out = StringIO()
        call_command("seed_public_bodies", str(path), *args, stdout=out)
        return out.getvalue()

    run.path = str(tmp_path / "public-bodies.csv")
    return run


def emails():
    return dict(PublicBody.non_filtered_objects.values_list("slug", "email"))


# --- dry run ---


def test_dry_run_writes_nothing(seed):
    seed([body_row("health")])
    before = PublicBody.non_filtered_objects.values().get()

    seed(
        [
            body_row("health", contact_email="new@health.example.com"),
            body_row("carlow-county-council", type="local_authority"),
            body_row("arts", nace_section_name="Arts"),
        ],
        "--dry-run",
    )

    assert PublicBody.non_filtered_objects.values().get() == before
    assert not Jurisdiction.objects.filter(slug="carlow-county").exists()
    assert not Category.objects.filter(name="Arts").exists()


def test_dry_run_on_an_empty_database_creates_no_classifications(seed):
    seed([body_row("health")], "--dry-run")

    assert not Classification.objects.exists()


def test_dry_run_reports_every_kind_of_change(seed):
    seed([body_row(s) for s in ("changes", "clears", "leaves", "vanishes", "same")])
    PublicBody.non_filtered_objects.create(
        name="By Hand",
        slug="by-hand",
        email="hand@example.com",
        jurisdiction=Jurisdiction.objects.get(slug="ireland"),
    )

    out = seed(
        [
            body_row("changes", contact_email="new@example.com"),
            body_row("clears", contact_email=""),
            body_row("leaves", foi_subject="false"),
            body_row("same"),
            body_row("arrives"),
        ],
        "--dry-run",
        "--max-body-drop=100",
        "--max-email-drop=100",
    )

    assert "arrives: foi@arrives.example.com" in out
    assert "changes: foi@changes.example.com -> new@example.com" in out
    assert "clears: foi@clears.example.com -> (none)" in out
    assert "leaves (not FOI-subject in the CSV)" in out
    assert "vanishes (not in the CSV)" in out
    assert "by-hand (made by hand, no CSV id)" in out
    assert "same" not in out


def test_dry_run_compares_with_the_lowercased_address_the_import_writes(seed):
    rows = [body_row("health", contact_email="FOI@Health.example.com")]
    seed(rows)

    assert "Emails changed: 0" in seed(rows, "--dry-run")


def test_dry_run_lists_kept_emails_separately(seed):
    seed([body_row("health")])

    out = seed(
        [body_row("health", contact_email="")],
        "--dry-run",
        "--keep-email=health",
    )

    assert "Emails cleared: 0" in out
    assert (
        "Emails kept by --keep-email: 1\n"
        "  health: keeps foi@health.example.com, the CSV has (none)" in out
    )


def test_dry_run_still_reports_when_a_limit_is_exceeded(seed, tmp_path):
    seed(body_rows(4))
    path = tmp_path / "short.csv"
    write_csv(path, body_rows(2))
    out = StringIO()

    with pytest.raises(CommandError, match="FOI bodies"):
        call_command("seed_public_bodies", str(path), "--dry-run", stdout=out)

    assert "body-3 (not in the CSV)" in out.getvalue()


# --- checks on the file ---


def test_stops_on_missing_column(seed, tmp_path):
    path = tmp_path / "missing.csv"
    fields = [f for f in CSV_FIELDS if f != "foi_email_verified"]
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerow(body_row("health"))

    with pytest.raises(CommandError, match="foi_email_verified"):
        call_command("seed_public_bodies", str(path))

    assert emails() == {}


def test_stops_on_truncated_row(seed, tmp_path):
    path = tmp_path / "truncated.csv"
    write_csv(path, [body_row("health"), body_row("arts")])
    text = path.read_text()
    path.write_text(text[: text.rindex("foi@arts") + 6])

    with pytest.raises(CommandError, match="line 3"):
        call_command("seed_public_bodies", str(path))

    assert emails() == {}


@pytest.mark.parametrize("column", ["id", "slug"])
def test_stops_on_duplicate(seed, column):
    rows = [body_row("health"), body_row("arts")]
    rows[1][column] = rows[0][column]

    with pytest.raises(CommandError, match=f"duplicate {column}"):
        seed(rows)

    assert emails() == {}


@pytest.mark.parametrize("column", ["id", "slug"])
def test_stops_on_blank(seed, column):
    with pytest.raises(CommandError, match=f"no {column}"):
        seed([{**body_row("health"), column: ""}])

    assert emails() == {}


# --- checks against the app ---


def test_stops_when_a_slug_belongs_to_a_body_with_another_id(seed):
    seed([body_row("health")])

    with pytest.raises(CommandError, match="health"):
        seed([body_row("health", id=BASE + "renamed")], "--max-body-drop=100")

    assert PublicBody.non_filtered_objects.count() == 1


def test_stops_on_sharp_drop_in_foi_bodies(seed):
    seed(body_rows(10))
    rows = body_rows(10)
    for row in rows[:2]:
        row["foi_subject"] = "false"
    rows[5]["contact_email"] = "new@example.com"

    with pytest.raises(CommandError, match="2 of 10 FOI bodies"):
        seed(rows, "--max-body-drop=10")

    assert emails()["body-5"] == "foi@body-5.example.com"


def test_new_bodies_do_not_hide_a_drop(seed):
    seed(body_rows(10))

    with pytest.raises(CommandError, match="10 of 10 FOI bodies"):
        seed([body_row(f"other-{i}") for i in range(10)])


def test_stops_on_sharp_drop_in_emails(seed):
    seed(body_rows(10))
    rows = body_rows(10)
    for row in rows[:2]:
        row["contact_email"] = ""

    with pytest.raises(CommandError, match="2 of 10 emails"):
        seed(rows, "--max-email-drop=10")

    assert emails()["body-0"] == "foi@body-0.example.com"


def test_imports_when_the_drop_equals_the_limit(seed):
    seed(body_rows(10))
    rows = body_rows(10)
    rows[0]["foi_subject"] = "false"
    rows[1]["contact_email"] = ""

    seed(rows, "--max-body-drop=10", "--max-email-drop=10")

    assert emails()["body-1"] == ""


def change_emails(rows, count):
    for i, row in enumerate(rows[:count]):
        row["contact_email"] = f"new-{i}@example.com"
    return rows


def test_stops_when_too_many_existing_emails_change(seed):
    seed(body_rows(12))

    with pytest.raises(CommandError, match="11 existing emails would change"):
        seed(change_emails(body_rows(12), 11))

    assert emails()["body-0"] == "foi@body-0.example.com"


def test_imports_when_email_changes_equal_the_limit(seed):
    seed(body_rows(12))

    seed(change_emails(body_rows(12), 10))

    assert emails()["body-9"] == "new-9@example.com"


def test_limit_on_email_changes_can_be_set(seed):
    seed(body_rows(3))

    with pytest.raises(CommandError, match="--max-email-changes"):
        seed(change_emails(body_rows(3), 2), "--max-email-changes=1")


def test_filling_in_missing_emails_does_not_count_as_a_change(seed):
    seed([body_row(f"body-{i}", contact_email="") for i in range(12)])

    seed(body_rows(12))

    assert emails()["body-11"] == "foi@body-11.example.com"


@pytest.mark.parametrize("value", ["-1", "101", "nan", "ten"])
def test_rejects_a_limit_that_is_not_a_percentage(seed, value):
    with pytest.raises(CommandError, match="is not a percentage"):
        seed(body_rows(1), f"--max-body-drop={value}")


@pytest.mark.parametrize(
    "email",
    [
        "foi@artscouncil.ieaddress",
        "foi@stewartscare.ie.how",  # .how is a real top-level domain
        "foi@health.ie, info@health.ie",
        "foi@health.ie ",
        "see website",
    ],
)
def test_stops_on_broken_email(seed, email):
    seed([body_row("health"), body_row("arts")])

    with pytest.raises(CommandError, match="health: '" + email):
        seed(
            [
                body_row("health", contact_email=email),
                body_row("arts", contact_email="new@example.com"),
            ]
        )

    assert emails()["arts"] == "foi@arts.example.com"


def test_ignores_broken_email_that_would_not_be_written(seed):
    broken = "foi@health.ieaddress"

    seed(
        [
            body_row("health", contact_email=broken),
            body_row("arts", contact_email=broken, foi_subject="false"),
        ],
        "--keep-email=health",
    )

    assert emails() == {"health": ""}


def test_hand_made_body_counts_towards_the_email_total(seed):
    PublicBody.non_filtered_objects.create(
        name="Health",
        slug="health",
        email="hand@example.com",
        jurisdiction=Jurisdiction.objects.get(slug="ireland"),
    )

    with pytest.raises(CommandError, match="1 of 1 emails"):
        seed([body_row("health", contact_email="")])


# --- never delete ---


def test_body_no_longer_in_csv_is_reported_and_left_alone(seed):
    seed(body_rows(2))

    out = seed(body_rows(1), "--max-body-drop=50")

    assert "body-1 (not in the CSV)" in out
    assert emails()["body-1"] == "foi@body-1.example.com"


# --- all or nothing ---


def test_failure_midway_leaves_nothing_behind(seed, monkeypatch):
    seed([body_row("health")])
    real_import_row = CSVImporter.import_row

    def fail_on_last(self, row):
        if row["slug"] == "last":
            raise RuntimeError("database went away")
        return real_import_row(self, row)

    monkeypatch.setattr(CSVImporter, "import_row", fail_on_last)

    with pytest.raises(RuntimeError):
        seed(
            [
                body_row("health", contact_email="new@example.com"),
                body_row("carlow-county-council", type="local_authority"),
                body_row("last"),
            ]
        )

    assert emails() == {"health": "foi@health.example.com"}
    assert not Jurisdiction.objects.filter(slug="carlow-county").exists()


def test_search_indexing_waits_for_commit(
    seed, monkeypatch, django_capture_on_commit_callbacks
):
    seed(body_rows(2))
    indexed = []
    monkeypatch.setattr(
        "froide.helper.search.utils.search_instance_save.delay",
        lambda label, pk: indexed.append(pk),
    )
    rows = body_rows(2)
    rows[0]["contact_email"] = ""  # hidden by the default manager

    with django_capture_on_commit_callbacks() as callbacks:
        seed(rows, "--max-email-drop=100")
    assert indexed == []

    for callback in callbacks:
        callback()
    assert set(indexed) == set(
        PublicBody.non_filtered_objects.values_list("pk", flat=True)
    )


@pytest.mark.django_db(transaction=True)
def test_log_says_the_import_is_saved_when_only_the_queue_fails(seed, monkeypatch):
    seed([body_row("health")])

    def refuse(*args):
        raise ConnectionRefusedError

    monkeypatch.setattr("froide.helper.search.utils.search_instance_save.delay", refuse)
    out = StringIO()
    monkeypatch.setattr("sys.stdout", out)

    with pytest.raises(ConnectionRefusedError):
        call_command("seed_public_bodies", seed.path)

    assert "Import saved." in out.getvalue()


# --- alerts ---

MANAGERS = override_settings(MANAGERS=[("Maintainer", "maintainer@example.com")])


@MANAGERS
def test_alert_lists_changed_and_cleared_emails(seed):
    seed([body_row("health"), body_row("arts")])

    seed(
        [
            body_row("health", contact_email="new@example.com"),
            body_row("arts", contact_email=""),
        ],
        "--alert",
        "--max-email-drop=100",
    )

    (message,) = mail.outbox
    assert message.to == ["maintainer@example.com"]
    assert "1 changed, 1 cleared" in message.subject
    assert "health: foi@health.example.com -> new@example.com" in message.body
    assert "arts: foi@arts.example.com -> (none)" in message.body


@MANAGERS
def test_no_alert_when_no_email_changes(seed):
    seed([body_row("health")])

    seed([body_row("health"), body_row("arts")], "--alert")

    assert mail.outbox == []


@MANAGERS
def test_no_alert_from_a_dry_run(seed):
    seed([body_row("health")])

    seed(
        [body_row("health", contact_email="new@example.com")],
        "--alert",
        "--dry-run",
    )

    assert mail.outbox == []


@MANAGERS
def test_emails_stay_unchanged_when_the_alert_cannot_be_sent(seed, monkeypatch):
    seed([body_row("health")])

    def refuse(*args, **kwargs):
        raise ConnectionRefusedError

    monkeypatch.setattr("django.core.mail.EmailMultiAlternatives.send", refuse)

    with pytest.raises(ConnectionRefusedError):
        seed([body_row("health", contact_email="new@example.com")], "--alert")

    assert emails() == {"health": "foi@health.example.com"}


@override_settings(MANAGERS=[])
def test_alert_without_a_recipient_stops_the_import(seed):
    with pytest.raises(CommandError, match="MANAGERS"):
        seed([body_row("health")], "--alert")

    assert emails() == {}
