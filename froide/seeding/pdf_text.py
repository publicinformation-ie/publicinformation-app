"""Pre-flight check that a PDF will yield text once filingcabinet ingests it.

filingcabinet extracts page text with pypdf's extract_text()
(filingcabinet/pdf_utils.py:278-280) and only falls back to OCR when that comes
back empty. run_ocr_on_image() returns "" rather than raising when pytesseract
is absent, so on a host without OCR a scanned PDF becomes a silently empty
document page. Checking with the same extractor here is therefore exactly
predictive: if this returns False, the published page would have no text.
"""

from pathlib import Path


def has_extractable_text(path) -> bool:
    path = Path(path)
    if path.suffix.lower() != ".pdf":
        return True

    try:
        from pypdf import PdfReader

        reader = PdfReader(str(path))
        for page in reader.pages:
            if (page.extract_text() or "").strip():
                return True
    except Exception:
        # A PDF pypdf cannot open would fail the same way in filingcabinet.
        return False
    return False
