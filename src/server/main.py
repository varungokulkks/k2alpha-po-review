"""HTTP API for the review UI. Vercel and uvicorn both load `app` from here."""

import logging
import time

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from ..logic.fixtures import QUOTE
from ..logic.models import Model, PoId, Version
from ..logic.rules import ACTIVE_RULE
from ..logic.session import ActionLog, blocked_if_stale, replay
from ..logic.versions import UnknownPoError, get_record
from .followup_prompt import SYSTEM_INSTRUCTION, build_followup_prompt, tidy_draft
from .gemini import LlmError, generate_text
from .views import ConfigView, QueueView, config_view, queue_view

log = logging.getLogger("uvicorn.error")

app = FastAPI(title="PO review API", docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)


class QueueRequest(Model):
    actions: ActionLog


class DraftRequest(Model):
    """Names a PO version. Its contents and the quote are read on the server, never taken from the browser."""

    actions: ActionLog
    po_id: PoId
    version: Version


class DraftResponse(Model):
    draft: str
    model: str


def fail(status: int, code: str, error: str, **extra: object) -> JSONResponse:
    return JSONResponse({"error": error, "code": code, **extra}, status_code=status)


@app.exception_handler(RequestValidationError)
async def invalid_request(_req: Request, _err: RequestValidationError) -> JSONResponse:
    return fail(400, "bad_request", "The request is not valid. Reset demo data and try again.")


@app.exception_handler(UnknownPoError)
async def unknown_po(_req: Request, err: UnknownPoError) -> JSONResponse:
    return fail(404, "not_found", f"{err} is not in the queue.")


@app.get("/api/config")
def get_config() -> ConfigView:
    return config_view()


@app.post("/api/queue")
def post_queue(body: QueueRequest) -> QueueView:
    return queue_view(replay(body.actions))


# Best-effort per-instance throttle so a public demo link can't burn through the free-tier quota.
WINDOW_SECONDS = 60
MAX_PER_WINDOW = 12
_hits: dict[str, list[float]] = {}


def throttled(ip: str) -> bool:
    now = time.monotonic()
    recent = [t for t in _hits.get(ip, []) if now - t < WINDOW_SECONDS]
    _hits[ip] = [*recent, now]
    return len(recent) >= MAX_PER_WINDOW


LLM_FAILURES = {
    "not_configured": (503, "The LLM key is not configured on the server."),
    "timeout": (502, "The LLM provider did not respond in time."),
    "rate_limited": (429, "The LLM provider is rate-limiting requests right now."),
    "provider_error": (502, "The LLM provider returned an error."),
    "empty_response": (502, "The LLM returned an empty draft."),
}


@app.post("/api/draft-followup", response_model=DraftResponse)
async def post_draft_followup(body: DraftRequest, request: Request):
    ip = request.headers.get("x-forwarded-for", "").split(",")[0].strip() or "local"
    if throttled(ip):
        return fail(429, "throttled", "Too many draft requests. Try again in a minute.")

    state = replay(body.actions).state
    blocked = blocked_if_stale(state, body.po_id, body.version)
    if blocked:
        message = f"{body.po_id} v{body.version} is no longer current."
        return fail(409, "stale_version", message, blocked=blocked.model_dump(mode="json", by_alias=True))

    po = get_record(state, body.po_id, body.version).versions[body.version]
    if ACTIVE_RULE.recommend(po, QUOTE).decision != "review":
        return fail(422, "not_needed", "This PO is eligible for auto-clear, so no follow-up is needed.")

    try:
        result = await generate_text(SYSTEM_INSTRUCTION, build_followup_prompt(po, QUOTE, ACTIVE_RULE))
    except LlmError as err:
        log.error("[draft-followup] %s: %s", err.code, err)
        status, message = LLM_FAILURES[err.code]
        return fail(status, err.code, message)
    return DraftResponse(draft=tidy_draft(result.text), model=result.model)
