from django.core.management import call_command

from froide.foirequest.models import FoiRequest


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
