# Run the app locally

This guide takes you from a fresh clone to the app running at `http://localhost:3000`, on Windows, macOS or Linux.

Locally the app runs as two processes, started together by one command:

| Process | Port | What it is |
|---|---|---|
| Python API (FastAPI on uvicorn) | `8000` | All the logic: PO versions, rules, metrics, LLM drafts |
| Web UI (Next.js) | `3000` | The screen you open. It forwards every `/api/*` call to port 8000 |

## 1. Install the prerequisites

| Tool | Version | Check with | Get it |
|---|---|---|---|
| Git | any recent | `git --version` | https://git-scm.com/downloads |
| Python | 3.11 or later | `py -3 --version` (Windows) or `python3 --version` | https://www.python.org/downloads/ |
| Node.js | 20.9 or later | `node --version` | https://nodejs.org (LTS) |

On Windows you can install all three with winget:

```powershell
winget install --id Git.Git -e
winget install --id Python.Python.3.12 -e
winget install --id OpenJS.NodeJS.LTS -e
```

Open a **new** terminal afterwards so it picks up the new commands.

## 2. Get the code

```powershell
git clone https://github.com/varungokulkks/k2alpha-po-review.git
cd k2alpha-po-review
```

## 3. Create the Python virtual environment

The virtual environment (`.venv`) keeps this project's Python libraries separate from the rest of your machine. It is git-ignored.

**Windows (PowerShell)**

```powershell
py -3 -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
```

**macOS / Linux**

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
```

`requirements.txt` holds what the API needs in production (FastAPI, httpx). `requirements-dev.txt` adds the local tools: uvicorn (local server), pytest (tests) and python-dotenv.

You do not need to activate the environment: the npm scripts find `.venv` on their own. To use it by hand, activate it with `.venv\Scripts\Activate.ps1` (Windows) or `source .venv/bin/activate` (macOS / Linux).

## 4. Install the web UI packages

```powershell
npm install
```

## 5. Add your LLM key (optional)

Only the **Draft follow-up** button needs a key. Everything else works without one.

1. Create a free key at https://aistudio.google.com/apikey (sign in, then **Create API key**).
2. Copy the example settings file:

   ```powershell
   copy .env.example .env.local      # macOS / Linux: cp .env.example .env.local
   ```

3. Open `.env.local` and paste the key after `GEMINI_API_KEY=`, with no spaces or quotes.

`.env.local` is git-ignored, so the key never reaches GitHub. Never paste it into code, and never give it a `NEXT_PUBLIC_` prefix (that would send it to the browser).

| Variable | Required | Default | Purpose |
|---|---|---|---|
| `GEMINI_API_KEY` | For drafts | none | Google AI Studio key, read by the Python API only |
| `GEMINI_MODEL` | No | `gemini-3.5-flash-lite` | Free-tier model used for drafts |
| `GEMINI_API_BASE_URL` | No | Google's API | Only for testing against a mock server |

## 6. Start the app

```powershell
npm run dev
```

This starts the API on port 8000 and the UI on port 3000. Open **http://localhost:3000**. Press `Ctrl+C` once to stop both.

> If PowerShell says *running scripts is disabled*, use `npm.cmd run dev` instead, or run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once.

Useful addresses while it runs:

| Address | What you see |
|---|---|
| http://localhost:3000 | The review app |
| http://localhost:3000/api/docs | Interactive API docs (Swagger UI) |
| http://localhost:3000/api/config | The quote, rules and rule comparison as JSON |

## 7. Check that it works

1. The header shows **Queue rule: R2: Exact match, digital only** and the queue lists 9 orders.
2. Open **PO-009**, click **Deliver v2 (quantity 12)**, then **Approve v1**. The approval is blocked and shows quantity 10 → 12.
3. Open **PO-008** and click **Draft follow-up**. With a key you get an editable note that says *Drafted by gemini-…*. Without a key you see **Draft unavailable** and can still approve.

## 8. Tests and build

```powershell
npm test             # Python tests (pytest)
npm run typecheck    # TypeScript type check
npm run build        # production build of the UI
npm start            # serve that build together with the API
```

## Editing the LLM prompt

The prompt text is in `prompts/`:

- `followup_system.txt` holds the rules for how the note is written.
- `followup_user.txt` is the per-PO message. Keep its `{placeholders}` as they are, because the code fills them in by name.

The API reads both files when it starts, so stop and rerun `npm run dev` after editing them.

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `No Python virtual environment at .venv` | Step 3 was skipped. Create `.venv` in the project folder. |
| Screen says *The review service is unavailable* | The API did not start. Look for a Python error in the terminal, often a missing library: rerun the `pip install` line. |
| `Address already in use` on port 3000 or 8000 | Another copy is still running. Close it, or start with `$env:API_PORT=8001; npm run dev` (PowerShell). |
| **Draft unavailable**: *key is not configured* | `GEMINI_API_KEY` is empty in `.env.local`, or the app was started before you saved it. Restart `npm run dev`. |
| **Draft unavailable**: *provider returned an error* | The key is wrong, or brand new (allow about a minute). Create a new key if it persists. |
| **Draft unavailable**: *rate-limiting* | The free tier allows a limited number of requests per minute. Wait a minute. |
| `node` or `py` not recognised | Open a new terminal after installing, or reinstall from the links in step 1. |

See [ARCHITECTURE.md](ARCHITECTURE.md) for how the pieces fit together and [PROCESS_FLOW.md](PROCESS_FLOW.md) for the review process step by step.
