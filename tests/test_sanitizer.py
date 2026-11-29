"""
Unit tests: HTML sanitisation helpers.
"""

from app.security import sanitise_string, strip_html
from app.services.model_output import extract_json_object as _extract_json
from app.services.model_output import sanitise_tree as _sanitise_dict
from app.services.model_output import strip_html as model_strip_html


class TestStripHtml:
    def test_removes_script_tag(self):
        result = strip_html("<script>alert('xss')</script>")
        assert "<script>" not in result
        assert "alert" in result  # text content preserved

    def test_removes_style_tag(self):
        result = strip_html("<style>body{color:red}</style>")
        assert "<style>" not in result

    def test_removes_anchor(self):
        result = strip_html('<a href="evil.com">click</a>')
        assert "<a" not in result
        assert "click" in result

    def test_plain_text_unchanged(self):
        result = strip_html("Hello, world!")
        assert result == "Hello, world!"

    def test_nested_tags(self):
        result = strip_html("<div><p><strong>text</strong></p></div>")
        assert "<" not in result
        assert "text" in result

    def test_empty_string(self):
        result = strip_html("")
        assert result == ""

    def test_strips_and_trims(self):
        result = strip_html("  <b>bold</b>  ")
        assert result == "bold"


class TestSanitiseString:
    def test_truncates_long_string(self):
        result = sanitise_string("A" * 1000, max_length=100)
        assert len(result) <= 100

    def test_removes_html_and_truncates(self):
        result = sanitise_string("<b>hello</b>" + "x" * 1000, max_length=50)
        assert "<b>" not in result
        assert len(result) <= 50


class TestGeminiStripHtml:
    def test_strips_html(self):
        result = model_strip_html("<p>Hello</p>")
        assert "<p>" not in result
        assert "Hello" in result

    def test_strips_bold(self):
        result = model_strip_html("<strong>bold text</strong>")
        assert "bold text" in result
        assert "<strong>" not in result


class TestSanitiseDict:
    def test_strips_html_from_strings(self):
        d = {"key": "<b>value</b>"}
        result = _sanitise_dict(d)
        assert result["key"] == "value"

    def test_handles_nested_dict(self):
        d = {"outer": {"inner": "<em>text</em>"}}
        result = _sanitise_dict(d)
        assert result["outer"]["inner"] == "text"

    def test_handles_list(self):
        d = {"items": ["<script>alert()</script>", "safe"]}
        result = _sanitise_dict(d)
        assert "<script>" not in result["items"][0]
        assert result["items"][1] == "safe"

    def test_preserves_numbers(self):
        d = {"count": 42, "rate": 3.14}
        result = _sanitise_dict(d)
        assert result["count"] == 42
        assert result["rate"] == 3.14

    def test_preserves_booleans(self):
        d = {"flag": True}
        result = _sanitise_dict(d)
        assert result["flag"] is True

    def test_handles_none(self):
        d = {"key": None}
        result = _sanitise_dict(d)
        assert result["key"] is None


class TestExtractJson:
    def test_plain_json(self):
        result = _extract_json('{"key": "value"}')
        assert result == {"key": "value"}

    def test_json_with_markdown_fence(self):
        result = _extract_json('```json\n{"key": "value"}\n```')
        assert result == {"key": "value"}

    def test_json_with_bare_fence(self):
        result = _extract_json('```\n{"key": 42}\n```')
        assert result == {"key": 42}

    def test_json_embedded_in_text(self):
        result = _extract_json('Here is the response: {"answer": "yes"} done.')
        assert result == {"answer": "yes"}

    def test_invalid_json_returns_none(self):
        result = _extract_json("this is not json at all")
        assert result is None

    def test_empty_string_returns_none(self):
        result = _extract_json("")
        assert result is None

    def test_nested_json(self):
        raw = '{"daily_routines": {"morning": []}}'
        result = _extract_json(raw)
        assert "daily_routines" in result
