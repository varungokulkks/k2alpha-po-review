# Technical architecture

A one-screen purchase order review app: a **Next.js (React)** user interface over a **Python (FastAPI)** API, deployed as two services in one **Vercel** project. The LLM is **Google Gemini** (free tier), called only from the server.

## At a glance

| Layer | Technology | Responsibility |
|---|---|---|
| UI | Next.js 16, React 19, TypeScript | Shows what the API returns; keeps the operator's action log in the browser tab |
| API | Python 3.12, FastAPI, Pydantic | All business logic: versions, rules, metrics, approval checks, LLM drafts |
| Data | JSON fixtures in `data/` | POs, PO-009 deliveries, the quote and verified outcomes. No database |
| Prompts | Plain text in `prompts/` | LLM system instruction and per-PO template |
| LLM | Gemini `gemini-3.5-flash-lite` over REST (httpx) | Drafts editable follow-up notes for POs that need review |
| Hosting | Vercel Services | `web` (Next.js) at `/`, `api` (FastAPI, serverless) at `/api` |

---

## 1. System context

```mermaid
flowchart LR
    OP(["Order-desk operator<br/>web browser"])

    subgraph VERCEL["Vercel project · k2alpha-po-review"]
        direction TB
        RT{{"Router<br/>vercel.json rewrites"}}
        WEB["web service<br/>Next.js UI"]
        API["api service<br/>FastAPI on Python 3.12<br/>(serverless function)"]
        ENV[("Sensitive env var<br/>GEMINI_API_KEY")]
        RT -- "/*" --> WEB
        RT -- "/api/*" --> API
        ENV -. read at runtime .-> API
    end

    GEM["Google Gemini API<br/>generativelanguage.googleapis.com"]
    GH["GitHub<br/>varungokulkks/k2alpha-po-review"]

    OP -- HTTPS --> RT
    API -- "HTTPS · key in x-goog-api-key header" --> GEM
    GH -- "push to main → build and deploy" --> VERCEL

    classDef ext fill:#eef2ff,stroke:#6366f1,color:#1e1b4b
    classDef svc fill:#f0fdf4,stroke:#16a34a,color:#14532d
    classDef secret fill:#fef2f2,stroke:#dc2626,color:#7f1d1d
    class GEM,GH ext
    class WEB,API svc
    class ENV secret
```

The browser talks to one origin. Vercel sends `/api/*` to the Python service and everything else to Next.js, so there is no CORS setup and the API key never leaves the server.

---

## 2. Components

```mermaid
flowchart TB
    subgraph BROWSER["Browser · src/components (TypeScript)"]
        direction LR
        RA["ReviewApp.tsx<br/>action log · one-at-a-time chain"]
        UIC["Queue · PoReview · DeliveryPanel<br/>RuleComparison · FollowupDraft"]
        CL["api.ts<br/>typed fetch client"]
        RA --> UIC
        RA --> CL
    end

    subgraph SERVER["Python API · src/server"]
        direction LR
        MAIN["main.py<br/>FastAPI routes · validation<br/>throttle · error mapping"]
        VIEWS["views.py<br/>response shapes"]
        FP["followup_prompt.py<br/>fills the prompt template"]
        GC["gemini.py<br/>REST client · 15 s timeout<br/>one fallback model"]
        MAIN --> VIEWS
        MAIN --> FP
        MAIN --> GC
    end

    subgraph LOGIC["Domain logic · src/logic (pure Python)"]
        direction LR
        SES["session.py<br/>replay action log"]
        VER["versions.py<br/>deliver · open · approve"]
        RUL["rules.py<br/>R1 · R2"]
        CMP["compare.py<br/>field checks · reasons"]
        EVA["evaluation.py<br/>rule metrics"]
        FIX["fixtures.py<br/>loads data/"]
        MOD["models.py · formatting.py"]
        SES --> VER
        VER --> RUL
        RUL --> CMP
        EVA --> RUL
        SES --> FIX
    end

    DATA[("data/*.json")]
    PR[("prompts/*.txt")]
    GEM["Gemini API"]

    CL -- "GET /api/config<br/>POST /api/queue<br/>POST /api/draft-followup" --> MAIN
    MAIN --> SES
    VIEWS --> EVA
    FIX --> DATA
    FP --> PR
    GC --> GEM

    classDef store fill:#fffbeb,stroke:#d97706,color:#78350f
    classDef ext fill:#eef2ff,stroke:#6366f1,color:#1e1b4b
    class DATA,PR store
    class GEM ext
```

| Folder | Contents |
|---|---|
| `src/app/` | Next.js page, layout, global styles |
| `src/components/` | Review UI and the typed API client |
| `src/server/` | FastAPI app, response views, Gemini client, prompt builder |
| `src/logic/` | Pure domain logic with no web or LLM code, fully unit-tested |
| `prompts/` | LLM prompt text, editable without touching code |
| `data/` | Fixtures (the supplied data) |
| `tests/` | pytest: versions, rules, metrics, LLM client (mocked), API |
| `scripts/` | Local launcher for API + UI, and the test runner |

---

## 3. Stateless server: action-log replay

Serverless functions can start fresh on any request, so the API keeps **no state between requests**. The browser keeps the list of operator actions and sends it each time; the API rebuilds the queue from the fixtures.

```mermaid
sequenceDiagram
    autonumber
    participant B as Browser (ReviewApp)
    participant A as FastAPI /api/queue
    participant S as session.replay()
    participant F as Fixtures (data/)

    Note over B: actions = [open PO-009, deliver v2]
    B->>A: POST {actions: [..., approve PO-009 v1]}
    A->>A: validate (Pydantic, max 500 actions)
    A->>F: initial queue (cached)
    A->>S: apply each action in order
    S->>S: approve v1? current is v2, so blocked
    S-->>A: state + blocked details
    A-->>B: {records, events, openedVersion, blocked}
    Note over B: keeps the action only if the server accepted it
```

Why this design:

- **Safe on serverless.** Any instance can answer any request, and nothing is lost when an instance stops.
- **The browser cannot fake the queue.** It sends only *what the operator did*, never PO contents or which version is current. The server decides everything from the fixtures.
- **Ordered.** The UI sends actions one at a time, in click order. A reset bumps a generation counter so late responses are ignored.

---

## 4. API

| Method and path | Request | Response |
|---|---|---|
| `GET /api/config` | none | Quote, rules, active rule, rule comparison metrics, verified notes |
| `POST /api/queue` | `{actions}` | `{records, events, openedVersion, blocked}` |
| `POST /api/draft-followup` | `{actions, poId, version}` | `{draft, model}` or `{error, code}` |
| `GET /api/docs` | none | Interactive Swagger UI |

**Error codes for drafts**

| HTTP | `code` | When |
|---|---|---|
| 400 | `bad_request` | Request body fails validation |
| 404 | `not_found` | Unknown PO id |
| 409 | `stale_version` | A newer version arrived; response includes what changed |
| 422 | `not_needed` | PO is eligible for auto-clear |
| 429 | `throttled` / `rate_limited` | Over 12 drafts a minute from one IP, or Gemini's own limit |
| 502 | `timeout` / `provider_error` / `empty_response` | Gemini did not answer usefully |
| 503 | `not_configured` | `GEMINI_API_KEY` missing on the server |

Any draft failure shows **Draft unavailable** in the UI; review and approval keep working.

---

## 5. Local and production runtime

```mermaid
flowchart LR
    subgraph LOCAL["Local · npm run dev"]
        direction TB
        DEV["scripts/dev.mjs"]
        N3["Next.js dev server<br/>localhost:3000"]
        U8["uvicorn · FastAPI<br/>127.0.0.1:8000"]
        ENVL[(".env.local<br/>git-ignored")]
        DEV --> N3
        DEV --> U8
        N3 -- "next.config.ts rewrite<br/>/api/* → :8000" --> U8
        ENVL -.-> U8
    end

    subgraph PROD["Production · Vercel"]
        direction TB
        R{{"vercel.json<br/>rewrites"}}
        W["web · Next.js"]
        P["api · FastAPI function"]
        ENVV[("Sensitive env var")]
        R -- "/*" --> W
        R -- "/api/*" --> P
        ENVV -.-> P
    end
```

The UI code is identical in both: it always calls relative `/api/...` paths. Locally Next.js forwards them to uvicorn; on Vercel the router does.

---

## 6. Security and reliability

| Concern | How it is handled |
|---|---|
| LLM key exposure | Read only by the Python API from the environment; sent in a request header, never a URL; never prefixed `NEXT_PUBLIC_`; `.env.local` is git-ignored; on Vercel it is a Sensitive variable |
| Tampered requests | Pydantic models with `extra="forbid"`, strict types and patterns; PO contents and the quote are read on the server, never taken from the browser |
| Approving outdated terms | Approval names the version on screen and succeeds only if it is still current; otherwise the API returns the field diff |
| Duplicate or late deliveries | Idempotent: replays are ignored, older versions never become current, conflicting re-sends are rejected |
| LLM outages | 15 s total timeout, one fallback model (`gemini-flash-latest`) on 404, 429 or 5xx, and a clear "Draft unavailable" state |
| Free-tier quota | Best-effort throttle of 12 drafts a minute per IP, per instance |
| LLM making decisions | It does not: rules and approvals are deterministic Python. The LLM only writes an editable suggestion |

---

## 7. Known limits

- Queue state lives in the browser tab, so reloading starts the demo again. A real system would store versions and approvals in a database and enforce the version check with a conditional write (for example `UPDATE … WHERE current_version = :viewed`).
- Every request replays the whole action log, capped at 500 actions. Fine for a demo session, not for a real queue.
- The throttle is per serverless instance, not global.

---

See [PROCESS_FLOW.md](PROCESS_FLOW.md) for the business process and [LOCAL_SETUP.md](LOCAL_SETUP.md) to run it locally.
