import pytest

from froide.seeding.pdf_text import has_extractable_text
from froide.seeding.tests.pdfs import PDF_WITH_TEXT, PDF_WITHOUT_TEXT


@pytest.fixture
def write_pdf(tmp_path):
    def write(name, data):
        path = tmp_path / name
        path.write_bytes(data)
        return path

    return write


def test_digital_native_pdf_has_text(write_pdf):
    assert has_extractable_text(write_pdf("good.pdf", PDF_WITH_TEXT)) is True


def test_textless_pdf_is_reported(write_pdf):
    assert has_extractable_text(write_pdf("scan.pdf", PDF_WITHOUT_TEXT)) is False


def test_unreadable_pdf_counts_as_textless(write_pdf):
    assert has_extractable_text(write_pdf("broken.pdf", b"not a pdf at all")) is False


def test_non_pdf_files_are_not_checked(write_pdf):
    # Only PDFs become filingcabinet Documents, so nothing else is gated.
    assert has_extractable_text(write_pdf("notes.txt", b"hello")) is True


def test_a_pdf_at_an_extensionless_path_is_still_checked(tmp_path):
    """TUS uploads land at extensionless temp paths; the real filename
    arrives separately and is what decides PDF-ness."""
    path = tmp_path / "tus-upload-abc123"
    path.write_bytes(PDF_WITHOUT_TEXT)

    assert has_extractable_text(path) is True  # no filename: suffix says "not a PDF"
    assert has_extractable_text(path, filename="scan.pdf") is False


def test_an_extensionless_path_with_a_non_pdf_filename_is_skipped(tmp_path):
    path = tmp_path / "tus-upload-def456"
    path.write_bytes(b"not a pdf at all")

    assert has_extractable_text(path, filename="notes.txt") is True
