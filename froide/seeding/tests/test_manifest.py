import json

import pytest

from froide.seeding.manifest import ManifestError, load_manifests, resolve_public_body


def test_load_manifests_reads_every_json_file_in_order(manifest_dir):
    manifest_dir("b.json", reference="ref-b")
    directory = manifest_dir("a.json", reference="ref-a")

    manifests = load_manifests(directory)

    assert [m.reference for m in manifests] == ["ref-a", "ref-b"]


def test_load_manifests_rejects_an_empty_directory(tmp_path):
    with pytest.raises(ManifestError, match="No \\*.json manifests"):
        load_manifests(tmp_path)


def test_load_manifests_rejects_duplicate_references(manifest_dir):
    manifest_dir("a.json", reference="same")
    directory = manifest_dir("b.json", reference="same")

    with pytest.raises(ManifestError, match="Duplicate reference 'same'"):
        load_manifests(directory)


def test_load_manifests_rejects_a_missing_required_field(manifest_dir):
    directory = manifest_dir.directory
    (directory / "bad.json").write_text(json.dumps({"title": "no reference"}))

    with pytest.raises(ManifestError, match="Missing required field"):
        load_manifests(directory)


def test_attachment_paths_resolve_relative_to_the_manifest(manifest_dir):
    directory = manifest_dir(attachments=["records.pdf"])

    manifest = load_manifests(directory)[0]

    assert manifest.attachment_paths == [directory / "records.pdf"]


def test_resolve_public_body_is_unambiguous_or_fails(seed_world):
    assert resolve_public_body("Department of Health") == seed_world["body"]
    with pytest.raises(ManifestError, match="No PublicBody matching"):
        resolve_public_body("Department of Nothing")
