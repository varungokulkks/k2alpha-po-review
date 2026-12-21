import asyncio
import json

import httpx
import pytest

from src.logic.fixtures import EVALUATION_ORDERS, PO009, QUOTE
from src.logic.rules import ACTIVE_RULE
from src.server.followup_prompt import build_followup_prompt, tidy_draft
from src.server.gemini import FALLBACK_MODEL, LlmError, generate_text

ORDERS = {o.po_id: o for o in EVALUATION_ORDERS}


def prompt_for(po):
    return build_followup_prompt(po, QUOTE, ACTIVE_RULE)


def test_prompts_load_from_files():
    from src.server.followup_prompt import SYSTEM_INSTRUCTION, USER_TEMPLATE

    assert SYSTEM_INSTRUCTION.startswith("You write short internal follow-up notes")
    assert "₹" in SYSTEM_INSTRUCTION  # read as UTF-8
    prompt = prompt_for(PO009["v2"])
    assert "{" not in prompt and "}" not in prompt  # every placeholder filled
    assert prompt.startswith("PO: PO-009 (version 2)")
    assert prompt.endswith("Write the follow-up note.")
    assert USER_TEMPLATE.count("{") == 10


def ok(text):
    return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": text}]}}]})


def generate(handler, **options):
    """Runs generate_text against a fake provider. Returns (result or LlmError, requests sent)."""
    calls = []

    async def record(request):
        calls.append(request)
        response = handler(request)
        return await response if asyncio.iscoroutine(response) else response

    options = {"api_key": "secret", "model": "m1", **options}
    try:
        return asyncio.run(generate_text("s", "p", transport=httpx.MockTransport(record), **options)), calls
    except LlmError as err:
        return err, calls


def test_prompt_marks_a_low_confidence_scan():
    p = prompt_for(ORDERS["PO-008"])
    assert "scanned document" in p
    assert "0.61 (LOW" in p
    assert "Unit price: PO ₹1,800 vs quote ₹1,300 (MISMATCH)" in p


def test_prompt_marks_a_high_confidence_scan():
    assert "0.98 (high" in prompt_for(ORDERS["PO-006"])


def test_prompt_describes_the_po009_correction():
    p = prompt_for(PO009["v2"])
    assert "PO: PO-009 (version 2)" in p
    assert "Quantity: PO 12 vs quote 10 (MISMATCH)" in p


def test_strips_markdown_from_the_draft():
    assert tidy_draft("**Check:**\n* one\n\n\n\nNext step: x") == "Check:\n- one\n\nNext step: x"


def test_fails_fast_without_a_key():
    err, calls = generate(lambda _: ok("x"), api_key="")
    assert err.code == "not_configured"
    assert calls == []


def test_sends_the_key_in_a_header_never_the_url():
    out, calls = generate(lambda _: ok("Draft note"))
    assert out == ("Draft note", "m1")
    assert "/models/m1:generateContent" in str(calls[0].url)
    assert "secret" not in str(calls[0].url)
    assert calls[0].headers["x-goog-api-key"] == "secret"
    assert json.loads(calls[0].content)["systemInstruction"] == {"parts": [{"text": "s"}]}


@pytest.mark.parametrize("status", [404, 429, 503])
def test_falls_back_once_when_the_model_is_unavailable(status):
    out, calls = generate(lambda r: httpx.Response(status) if "m1" in str(r.url) else ok("from fallback"))
    assert out.model == FALLBACK_MODEL
    assert len(calls) == 2


def test_does_not_retry_on_400():
    err, calls = generate(lambda _: httpx.Response(400, text="bad"))
    assert err.code == "provider_error"
    assert len(calls) == 1


def test_empty_candidate_is_a_failure():
    err, _ = generate(lambda _: httpx.Response(200, json={"candidates": [{"finishReason": "SAFETY"}]}))
    assert err.code == "empty_response"


def test_unreadable_response_is_a_failure():
    err, _ = generate(lambda _: httpx.Response(200, text="<html>"))
    assert err.code == "provider_error"


def test_times_out():
    async def slow(_):
        await asyncio.sleep(5)

    err, _ = generate(slow, timeout=0.02)
    assert err.code == "timeout"
