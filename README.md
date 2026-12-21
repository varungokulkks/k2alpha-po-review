# Purchase order review

A one-screen tool for checking each purchase order (PO) against the approved quote before accepting it. It handles buyer corrections that arrive mid-review, compares two auto-clear rules on verified data, and drafts follow-up notes with an LLM.

The logic and the API are Python (FastAPI). The screen is a Next.js (React) page that only displays what the API returns. The supplied fixtures are the data; there is no database.

## Documentation

| Document | What it covers |
|---|---|
| [docs/LOCAL_SETUP.md](docs/LOCAL_SETUP.md) | Step-by-step guide to run the app on your machine, with troubleshooting |
| [docs/PROCESS_FLOW.md](docs/PROCESS_FLOW.md) | Process flow diagrams: review, clearance decision, mid-review correction, LLM follow-up |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Technical architecture diagrams: system context, components, stateless replay, API, deployment |

## Try it

1. **Review a PO.** Open any order in the queue. The review pane shows the version on screen, the SKU, quantity and extracted unit price against the quote (mismatches are circled), the queue rule's recommendation and the reasons.
2. **Correction mid-review.** PO-009 v1 starts in manual review.
   - Open PO-009 (v1, eligible for auto-clear).
   - Choose **Deliver v2 (quantity 12)** in the side panel. The queue moves to v2; your screen stays on v1.
   - Choose **Approve v1**. The approval is blocked, and the pane shows that quantity went 10 → 12 and the recommendation went from Eligible for auto-clear to Needs review.
   - Choose **Open v2**, then **Replay v1 delivery**. The queue still has one PO-009, at v2, and the log records the ignored replay.
3. **Rule comparison** is in the side panel. The header names the rule the queue uses.
4. **Draft follow-up** appears on any PO that needs review. Try PO-008 (low-confidence scan) or PO-009 v2.

**Reset demo data** restores the starting state.

## Rule comparison (PO-001 to PO-008, v1)

| | R1: exact match | R2: exact match, digital only |
|---|---|---|
| Auto-clears / total | 4/8 (50%) | 1/8 (12.5%) |
| Incorrect clears / auto-clears | 1/4 (25%) | 0/1 (0%) |
| Scans: auto-clears / total | 3/4 (75%) | 0/4 (0%) |
| Scans: incorrect clears / auto-clears | 1/3 (33.3%) | N/A (0/0) |

A clear is incorrect when the verified outcome is Review. Verified outcomes live in `data/verified-outcomes.json` and are joined only when scoring, so no rule can read them.

**The queue uses R2.** R1's one incorrect clear is PO-006, a scan extracted as ₹1,300 at 0.98 confidence when the real price was ₹1,800. A wrong auto-clear commits the distributor to terms nobody checked; an extra review costs a few minutes. R2 sends every scan to a person and clears digital orders exactly as R1 does.

**Why not a confidence threshold?** It is the obvious second condition, but the data argues against it: PO-006 was wrong at 0.98 and PO-007 was right at 0.62. "Exact match and confidence ≥ 0.9" clears 3/8 with 1/3 incorrect (1/2 on scans), which is worse than R1 on scans. Confidence is still shown, and low-confidence scans (below 0.8) are flagged so the operator checks the original first. Eight orders is a small sample; the scan rule should be revisited once more verified scans exist.

## How it works

### Versions (`src/logic/versions.py`)
- One record per PO id, whatever is delivered or replayed.
- The current version is the highest version number received; deliveries never move it backwards.
- Deliveries are idempotent. Replaying a version already received is logged and ignored. An older version arriving late is kept in history but never becomes current. The same version re-sent with different content is rejected as a conflict, since a change needs a new version number.
- An approval names the version the operator looked at, and succeeds only if that version is still current. A blocked approval returns the field diff and the recommendation before and after. A correction that lands after approval reopens the PO.

### State (`src/logic/session.py`)
The API keeps no state between requests, which suits serverless hosting. The browser keeps the list of operator actions (open, deliver, approve) and sends it with each request; the API replays it over the fixtures to rebuild the queue. The browser never sends queue state or PO contents, so it cannot claim an outdated version is current. Actions run one at a time in click order, and an action the API rejects is not kept.

### Rules and evaluation (`src/logic/rules.py`, `src/logic/evaluation.py`)
- Each rule returns a decision plus concrete reasons, for example "Unit price ₹1,350 is ₹50 (3.8%) above the quoted ₹1,300."
- Metrics are ratios whose value is `None` for a zero denominator, displayed as N/A.

### Draft follow-up (`src/server/`)
- The browser names the PO version on screen. The API rebuilds the queue, refuses the draft if that version is no longer current, reads the PO and quote itself, re-runs the active rule and builds the prompt.
- Gemini is called over REST with the key from `GEMINI_API_KEY`, sent as a header. Calls time out after 15 s; on 404, 429 or 5xx the API tries `gemini-flash-latest` once.
- The prompt asks for an operator note: why the PO needs review, what to check, and the next step. For a low-confidence scan, the first check is the original document, before contacting the buyer.
- The prompt text lives in `prompts/`: `followup_system.txt` is the system instruction and `followup_user.txt` is the per-PO template, whose `{placeholders}` are filled from the PO, quote and rule result. Both are read when the API starts, so restart it after editing them.
- On any failure the UI shows **Draft unavailable** with the reason, keeps an editable note field, and leaves review and approval working.
- A best-effort per-IP throttle (12 a minute per instance) protects the free-tier quota on the public demo.

### API
| Endpoint | Purpose |
|---|---|
| `GET /api/config` | Quote, rules, the rule in use, and the rule comparison |
| `POST /api/queue` | `{actions}` → the queue, the event log, and whether the last action was blocked |
| `POST /api/draft-followup` | `{actions, poId, version}` → `{draft, model}`, or `{error, code}` |

Interactive docs are at `/api/docs` while the API runs.

## Repository layout

| Location | Contents |
|---|---|
| `src/logic/` | PO version handling, clearance rules, evaluation, fixtures and action replay (Python) |
| `src/server/` | FastAPI app (`main.py`), the views it returns, Gemini client and follow-up prompt builder (Python) |
| `prompts/` | LLM prompt text: system instruction and per-PO template |
| `src/app/`, `src/components/` | Next.js page, styles and review UI (TypeScript) |
| `tests/` | Python tests for versions, rules, metrics, the LLM client and the API |
| `data/` | PO, PO-009 delivery, quote and verified-outcome fixtures |
| `scripts/` | Starts the API and UI together; runs the tests |
| `vercel.json` | Deploys the UI and the API as two Vercel services in one project |
| `.env.example` | Environment variable names with placeholder values |

## Run locally

Full guide: [docs/LOCAL_SETUP.md](docs/LOCAL_SETUP.md). Short version: needs Python 3.11 or later and Node.js 20.9 or later. In PowerShell:

```powershell
py -3 -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
npm install
copy .env.example .env.local   # then put your Gemini key in .env.local
npm run dev                    # API on :8000, UI on http://localhost:3000
npm test                       # Python tests
npm run typecheck
npm run build
```

On macOS or Linux use `python3 -m venv .venv`, `.venv/bin/python` and `cp`.

Without a key, everything works except drafting, which shows Draft unavailable.

## Deploy on Vercel

The project uses [Vercel Services](https://vercel.com/docs/services) (beta): `vercel.json` defines a Next.js service and a FastAPI service, both rooted at the repository root, and routes `/api/*` to FastAPI.

1. Import the repository in Vercel. The build settings come from `vercel.json`.
2. In **Settings → Environment Variables**, add `GEMINI_API_KEY` with your key from Google AI Studio, marked **Sensitive**, for Production and Preview. Optionally add `GEMINI_MODEL` (default `gemini-3.5-flash-lite`).
3. Deploy, then open the app and use Draft follow-up on PO-008 to confirm the key works.

## Limits

- Queue state lives in the browser tab, as the brief allows; reloading the page starts the demo again. A real system would keep versions and approvals in a database and enforce the version check with a conditional write (for example `UPDATE … WHERE current_version = :viewed`).
- Each request replays the whole action log, capped at 500 actions. That is cheap for a demo session, not for a real queue.
- The throttle is per serverless instance, not global.
