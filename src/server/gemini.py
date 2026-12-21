"""Minimal Gemini client (REST, no SDK). The API key is read from the server environment only."""

import asyncio
import os
from typing import Literal, NamedTuple
from urllib.parse import quote

import httpx

DEFAULT_MODEL = "gemini-3.5-flash-lite"
# Tried once if the configured model is unavailable (retired, unknown or overloaded).
FALLBACK_MODEL = "gemini-flash-latest"
DEFAULT_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
TIMEOUT_SECONDS = 15.0

LlmErrorCode = Literal["not_configured", "timeout", "rate_limited", "provider_error", "empty_response"]


class LlmError(Exception):
    def __init__(self, code: LlmErrorCode, message: str, status: int | None = None):
        super().__init__(message)
        self.code = code
        self.status = status


class Generated(NamedTuple):
    text: str
    model: str


async def _call_model(client: httpx.AsyncClient, url: str, api_key: str, model: str, body: dict, timeout: float) -> str:
    try:
        # asyncio.timeout limits the whole call; httpx's own timeout only limits each network step.
        async with asyncio.timeout(timeout):
            res = await client.post(url, headers={"x-goog-api-key": api_key}, json=body, timeout=timeout)
    except (TimeoutError, httpx.TimeoutException) as err:
        raise LlmError("timeout", f"No response from {model} within {timeout} s") from err
    except (httpx.HTTPError, httpx.InvalidURL) as err:
        raise LlmError("provider_error", f"Could not reach the LLM provider: {type(err).__name__}") from err

    if res.status_code == 429:
        raise LlmError("rate_limited", f"Rate limited by provider ({model})", 429)
    if not res.is_success:
        raise LlmError("provider_error", f"HTTP {res.status_code} for {model}: {res.text[:300]}", res.status_code)

    try:
        data = res.json()
        candidate = (data.get("candidates") or [{}])[0]
        parts = (candidate.get("content") or {}).get("parts") or []
        text = "".join(p.get("text") or "" for p in parts if not p.get("thought")).strip()
    except (ValueError, AttributeError, TypeError, IndexError) as err:
        raise LlmError("provider_error", f"Unreadable response from {model}") from err
    if not text:
        why = (data.get("promptFeedback") or {}).get("blockReason") or candidate.get("finishReason") or "no text"
        raise LlmError("empty_response", f"Model returned no text ({why})")
    return text


async def generate_text(
    system: str,
    prompt: str,
    *,
    api_key: str | None = None,
    model: str | None = None,
    timeout: float = TIMEOUT_SECONDS,
    transport: httpx.AsyncBaseTransport | None = None,  # replaced in tests
) -> Generated:
    """Calls the configured model; falls back once to FALLBACK_MODEL on 404, 429 or 5xx."""
    api_key = (os.environ.get("GEMINI_API_KEY", "") if api_key is None else api_key).strip()
    if not api_key:
        raise LlmError("not_configured", "GEMINI_API_KEY is not set on the server")

    base_url = os.environ.get("GEMINI_API_BASE_URL") or DEFAULT_BASE_URL
    primary = model or os.environ.get("GEMINI_MODEL") or DEFAULT_MODEL
    body = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"maxOutputTokens": 4096},
    }

    async with httpx.AsyncClient(transport=transport) as client:

        async def call(name: str) -> Generated:
            url = f"{base_url}/models/{quote(name, safe='')}:generateContent"
            return Generated(await _call_model(client, url, api_key, name, body, timeout), name)

        try:
            return await call(primary)
        except LlmError as err:
            unavailable = err.status is not None and (err.status in (404, 429) or err.status >= 500)
            if not unavailable or primary == FALLBACK_MODEL:
                raise
        return await call(FALLBACK_MODEL)
