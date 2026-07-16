from froide.helper.text_utils import redact_content


def test_irish_mobile_number_is_redacted():
    text = "You can reach me on 087 123 4567 or via email."
    result = redact_content(text)
    assert "087 123 4567" not in result
    assert "4567" not in result


def test_irish_landline_with_area_code_is_redacted():
    text = "Call the office at 01 234 5678 for records."
    result = redact_content(text)
    assert "01 234 5678" not in result


def test_pps_number_is_redacted():
    text = "My PPS number is 1234567T for reference."
    result = redact_content(text)
    assert "1234567T" not in result


def test_ordinary_text_is_left_alone():
    text = "The decision was made on 15 July 2026 and covers section 3."
    result = redact_content(text)
    assert result == text
