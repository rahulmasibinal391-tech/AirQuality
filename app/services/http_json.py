"""Shared helper for calling upstream JSON APIs that must never crash a request."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any

import httpx

logger = logging.getLogger(__name__)

QueryValue = str | int | float | bool | None
JSONObject = dict[str, Any]


async def get_json(
    client: httpx.AsyncClient,
    url: str,
    params: Mapping[str, QueryValue],
    *,
    label: str,
) -> JSONObject:
    """
    GET ``url`` and return the decoded JSON object.

    Any network error, non-2xx status or non-object body is logged and turned
    into an empty dict, so callers can degrade gracefully.
    """
    try:
        response = await client.get(url, params=params)
        response.raise_for_status()
        data = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        logger.warning("%s API error: %s", label, type(exc).__name__)
        return {}
    return data if isinstance(data, dict) else {}
