from django.utils.safestring import SafeString

from ..highlights import sanitize_highlight


def test_sanitize_highlight_escapes_markup_but_keeps_match_tags():
    raw = 'Report <script>alert("x")</script> about <em>quarries</em> & more'

    result = sanitize_highlight(raw)

    assert isinstance(result, SafeString)
    text = str(result)
    assert "<script>" not in text
    assert "&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt;" in text
    assert "<em>quarries</em>" in text
    assert "&amp; more" in text


def test_sanitize_highlight_does_not_unescape_escaped_text():
    raw = "literal &lt;em&gt; stays escaped, <em>match</em>"

    text = str(sanitize_highlight(raw))

    assert "&amp;lt;em&amp;gt;" in text
    assert "<em>match</em>" in text


def test_sanitize_highlight_empty():
    assert sanitize_highlight("") == ""
    assert sanitize_highlight(None) == ""
