from froide.foirequest.models import FoiRequest
from froide.seeding.manifest import load_manifests
from froide.seeding.seeder import seed_request


def test_seed_request_creates_a_resolved_public_request(seed_world, manifest_dir):
    manifest = load_manifests(manifest_dir())[0]

    foirequest, created = seed_request(manifest, seed_world["user"], seed_world["body"])

    assert created is True
    assert foirequest.reference == "own-2026-001"
    assert foirequest.status == "resolved"
    assert foirequest.resolution == "successful"
    assert foirequest.public is True
    assert foirequest.visibility == 2
    assert foirequest.law == seed_world["law"]
    assert len(foirequest.messages) == 2


def test_seeding_twice_updates_rather_than_duplicating(seed_world, manifest_dir):
    directory = manifest_dir()
    manifest = load_manifests(directory)[0]
    seed_request(manifest, seed_world["user"], seed_world["body"])

    directory = manifest_dir(title="Corrected title")
    manifest = load_manifests(directory)[0]
    foirequest, created = seed_request(manifest, seed_world["user"], seed_world["body"])

    assert created is False
    assert FoiRequest.objects.filter(reference="own-2026-001").count() == 1
    assert foirequest.title == "Corrected title"
    # Messages are not rebuilt on update: their attachments may already have
    # published Document pages whose URLs must not change.
    assert len(foirequest.messages) == 2
