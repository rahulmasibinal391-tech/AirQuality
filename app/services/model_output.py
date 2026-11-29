"""
Helpers for turning untrusted LLM output into safe, structured data.

Every string the model returns is treated as untrusted: HTML is stripped and
JSON is extracted defensively before Pydantic validation.
"""

from __future__ import annotations

import json
import re
from typing import Any

from app.security import strip_html

__all__ = ["JSONValue", "extract_json_object", "sanitise_tree", "strip_html"]

_CODE_FENCE_RE = re.compile(r"```(?:json)?\s*")
_JSON_OBJECT_RE = re.compile(r"\{.*\}", re.DOTALL)


JSONValue = str | int | float | bool | None | list["JSONValue"] | dict[str, "JSONValue"]


def sanitise_tree(obj: JSONValue) -> JSONValue:
    """Recursively strip HTML from every string inside a dict/list structure."""
    if isinstance(obj, str):
        return strip_html(obj)
    if isinstance(obj, list):
        return [sanitise_tree(item) for item in obj]
    if isinstance(obj, dict):
        return {key: sanitise_tree(value) for key, value in obj.items()}
    return obj


def extract_json_object(text: str) -> dict[str, Any] | None:
    """
    Extract the first JSON object from a model response.

    Handles responses wrapped in markdown code fences or surrounded by prose.
    Returns ``None`` when no JSON object can be parsed.
    """
    cleaned = _CODE_FENCE_RE.sub("", text).strip()
    for candidate in (cleaned, _first_object(cleaned)):
        if candidate is None:
            continue
        try:
            parsed = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, dict):
            return parsed
    return None


def _first_object(text: str) -> str | None:
    match = _JSON_OBJECT_RE.search(text)
    return match.group() if match else None
