from django.core.management import call_command

import pytest

from froide.foirequest.models import FoiRequest
from froide.seeding.tests.pdfs import PDF_WITH_TEXT, PDF_WITHOUT_TEXT


def test_command_seeds_a_request_from_a_manifest_directory(seed_world, manifest_dir):
    directory = manifest_dir()

    call_command("seed_foi_requests", str(directory), "--confirm-reviewed")

    req = FoiRequest.objects.get(reference="own-2026-001")
    assert req.title == "Records relating to hospital waiting lists"
    assert req.public_body == seed_world["body"]
    assert req.user == seed_world["user"]
    assert req.messages[0].kind == "import"
    assert req.messages[1].kind == "import"


def test_old_command_names_are_gone(seed_world):
    from django.core.management import get_commands

    commands = get_commands()
    assert "seed_own_foi_request" not in commands
    assert "seed_historical_requests" not in commands


def test_running_the_command_twice_produces_one_request(seed_world, manifest_dir):
    directory = manifest_dir()

    call_command("seed_foi_requests", str(directory), "--confirm-reviewed")
    call_command("seed_foi_requests", str(directory), "--confirm-reviewed")

    assert FoiRequest.objects.filter(reference="own-2026-001").count() == 1


def test_an_ambiguous_public_body_fails_before_any_write(seed_world, manifest_dir):
    from froide.foirequest.tests.factories import PublicBodyFactory

    # Neither candidate is an exact match for "Department of Health" — an
    # exact match would resolve unambiguously (see test_manifest.py), so this
    # exercises genuine ambiguity between two partial matches.
    PublicBodyFactory.create(
        jurisdiction=seed_world["jurisdiction"], name="Department of Health and Care"
    )
    PublicBodyFactory.create(
        jurisdiction=seed_world["jurisdiction"], name="Department of Health and Welfare"
    )
    directory = manifest_dir(public_body="Department of Health and")

    with pytest.raises(Exception, match="Ambiguous public_body"):
        call_command("seed_foi_requests", str(directory), "--confirm-reviewed")

    assert not FoiRequest.objects.filter(reference="own-2026-001").exists()


def test_omitting_confirm_reviewed_refuses_to_run(seed_world, manifest_dir):
    directory = manifest_dir()

    with pytest.raises(Exception, match="--confirm-reviewed"):
        call_command("seed_foi_requests", str(directory))

    assert not FoiRequest.objects.exists()


def test_running_as_a_superuser_refuses(seed_world, manifest_dir):
    user = seed_world["user"]
    user.is_superuser = True
    user.save()
    directory = manifest_dir()

    with pytest.raises(Exception, match="superuser"):
        call_command("seed_foi_requests", str(directory), "--confirm-reviewed")

    assert not FoiRequest.objects.exists()


def test_dry_run_writes_nothing_and_needs_no_confirmation(seed_world, manifest_dir):
    directory = manifest_dir()

    call_command("seed_foi_requests", str(directory), "--dry-run")

    assert not FoiRequest.objects.exists()


def test_dry_run_reports_what_would_be_created(seed_world, manifest_dir, capsys):
    directory = manifest_dir()

    call_command("seed_foi_requests", str(directory), "--dry-run")

    out = capsys.readouterr().out
    assert "own-2026-001" in out
    assert "Department of Health" in out
    assert "no changes written" in out


def test_dry_run_still_fails_on_an_unresolvable_body(seed_world, manifest_dir):
    directory = manifest_dir(public_body="Department of Nothing")

    with pytest.raises(Exception, match="No PublicBody matching"):
        call_command("seed_foi_requests", str(directory), "--dry-run")


def test_user_flag_overrides_the_manifest(seed_world, manifest_dir):
    from froide.foirequest.tests.factories import UserFactory

    other = UserFactory.create(username="other", email="other@example.com")
    directory = manifest_dir()

    call_command(
        "seed_foi_requests",
        str(directory),
        "--confirm-reviewed",
        "--user",
        "other@example.com",
    )

    assert FoiRequest.objects.get(reference="own-2026-001").user == other


def test_a_pdf_without_text_aborts_the_run(seed_world, manifest_dir):
    directory = manifest_dir(attachments=["scan.pdf"])
    (directory / "scan.pdf").write_bytes(PDF_WITHOUT_TEXT)

    with pytest.raises(Exception, match="scan.pdf"):
        call_command("seed_foi_requests", str(directory), "--confirm-reviewed")

    assert not FoiRequest.objects.exists()


def test_the_textless_pdf_check_names_every_offending_file(seed_world, manifest_dir):
    directory = manifest_dir(attachments=["good.pdf", "scan-a.pdf", "scan-b.pdf"])
    (directory / "good.pdf").write_bytes(PDF_WITH_TEXT)
    (directory / "scan-a.pdf").write_bytes(PDF_WITHOUT_TEXT)
    (directory / "scan-b.pdf").write_bytes(PDF_WITHOUT_TEXT)

    with pytest.raises(Exception) as excinfo:
        call_command("seed_foi_requests", str(directory), "--confirm-reviewed")

    message = str(excinfo.value)
    assert "scan-a.pdf" in message
    assert "scan-b.pdf" in message
    assert "good.pdf" not in message


def test_a_missing_attachment_aborts_the_run(seed_world, manifest_dir):
    directory = manifest_dir(attachments=["absent.pdf"])

    with pytest.raises(Exception, match="absent.pdf"):
        call_command("seed_foi_requests", str(directory), "--confirm-reviewed")

    assert not FoiRequest.objects.exists()


def test_a_pdf_with_text_seeds_normally(seed_world, manifest_dir):
    directory = manifest_dir(attachments=["good.pdf"])
    (directory / "good.pdf").write_bytes(PDF_WITH_TEXT)

    call_command("seed_foi_requests", str(directory), "--confirm-reviewed")

    req = FoiRequest.objects.get(reference="own-2026-001")
    assert req.messages[1].foiattachment_set.count() == 1
