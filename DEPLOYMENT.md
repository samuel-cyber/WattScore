# Deploying WattScore

## Architecture

The browser loads the Next.js 14 frontend from **Vercel** (`frontend/`). The frontend calls the FastAPI backend on **Render** (`backend/`) directly over HTTPS, at the URL baked in as `NEXT_PUBLIC_API_URL`. There is no database. The backend loads the three synthetic demo businesses from `backend/data/demo/*.json` into memory at start-up, reads NASA POWER weather and the golden receipt extractions from `backend/data/cache/`, and forgets anything added through the API when it restarts. If the backend can't be reached, the frontend falls back to the mock JSON bundled in `frontend/public/mocks/`, so the demo never goes blank.

```
browser ──> Vercel (Next.js, frontend/) ──fetch──> Render (FastAPI, backend/) ──> AI/ML API (/extract only)
```

## 1. Backend on Render

### Option A: Blueprint (recommended)

1. In the Render dashboard, choose **New → Blueprint** and connect the GitHub repository. Render reads `render.yaml` at the repo root.
2. Render proposes one web service, `wattscore-api`. It asks for the variables marked `sync: false`. For now, leave `ALLOWED_ORIGINS`, `VERCEL_PROJECT_NAME` and `VERCEL_TEAM_SLUG` empty (you fill them in at step 3 below), and paste your AI/ML API key into `LLM_API_KEY`. That is the only place the key goes: never in `render.yaml`, the repo or Vercel.
3. Click **Apply** and wait for the first deploy to finish. The build log ends with `Uvicorn running on http://0.0.0.0:...`.

### Option B: Manual web service

**New → Web Service**, connect the repo, then set:

| Setting | Value |
| --- | --- |
| Root directory | `backend` |
| Runtime | Python 3 |
| Build command | `pip install -r requirements.txt` |
| Start command | `uvicorn app.main:app --host 0.0.0.0 --port $PORT` |
| Health check path | `/health` |
| Instance type | Free is fine for the demo |

### Environment variables

| Variable | Example | What it does |
| --- | --- | --- |
| `PYTHON_VERSION` | `3.12.7` | Pins Render's Python. Set by `render.yaml`. |
| `LLM_PROVIDER` | `aimlapi` | Which service reads receipts: `aimlapi` (AI/ML API, OpenAI-compatible; the default) or `anthropic` (Claude API directly). Set by `render.yaml`. |
| `LLM_BASE_URL` | `https://api.aimlapi.com/v1` | AI/ML API endpoint (used only when `LLM_PROVIDER=aimlapi`). Set by `render.yaml`; it also defaults to this when unset. |
| `LLM_MODEL` | `anthropic/claude-haiku-5-5` | Vision model for extraction. Set by `render.yaml`. When unset it defaults to `anthropic/claude-haiku-5-5` on aimlapi and `claude-sonnet-5-5` on anthropic. Any AI/ML API model that accepts `image_url` and `response_format: json_schema` works. |
| `LLM_API_KEY` | *(secret)* | The key for `LLM_PROVIDER` (an AI/ML API key for `aimlapi`). **Set it in the Render dashboard only** (`sync: false` in `render.yaml`); never commit it. If it's missing, uploads of new images return **503 `extraction_failed`**. The three golden images still work, because their results are cached. |
| `ALLOWED_ORIGINS` | `https://wattscore.vercel.app` | Comma-separated exact origins allowed by CORS: your production Vercel URL and any custom domain. No trailing slash. `http://localhost:3000` is always allowed. |
| `VERCEL_PROJECT_NAME` | `wattscore` | The Vercel project name. It allows that project's preview deployments (`https://wattscore-<anything>.vercel.app`) and `https://wattscore.vercel.app`. Lowercase letters, digits and hyphens only. Leave it empty to allow only `ALLOWED_ORIGINS`. |
| `VERCEL_TEAM_SLUG` | `samuels-projects` | Optional. Narrows previews to `https://<project>-<anything>-<team>.vercel.app`, so another Vercel account can't get through by naming its project `wattscore-something`. Take it from any preview URL: it's the last part before `.vercel.app`. |

Render sets `PORT` itself.

### Free tier sleep

A free Render service sleeps after about 15 minutes without traffic, and the first request after that takes roughly 30 to 60 seconds. The frontend handles this:

- On load it calls `/health` (60 s timeout). If that takes longer than 2 s, a slim banner says **"Waking up the engine…"**.
- GET requests time out after 15 s. If the engine is unreachable, it gets one retry, then the bundled mock data is shown, with "Live engine unavailable, showing cached demo" in the banner. Once the engine is awake, a page reload shows live data.
- Writes (uploads, readings, reset) don't fall back. They show the error message instead.

**Before a live demo or judging window, open `https://<your-api>.onrender.com/health` and all three businesses once to wake the server.** Optionally, point an uptime pinger at `/health` every 10 minutes during judging.

## 2. Frontend on Vercel

1. In Vercel, choose **Add New → Project** and import the GitHub repository.
2. Set **Root Directory** to `frontend`. The framework preset is detected as **Next.js**; keep the default build (`next build`) and output settings.
3. Under **Environment Variables**, add:

   | Variable | Value | Environments |
   | --- | --- | --- |
   | `NEXT_PUBLIC_API_URL` | your Render URL, e.g. `https://wattscore-api.onrender.com` (no trailing slash) | Production and Preview |

4. Click **Deploy**.

`NEXT_PUBLIC_` variables are **baked into the JavaScript at build time**. Changing `NEXT_PUBLIC_API_URL` has no effect until you **redeploy** (Deployments → ⋯ → Redeploy). Leaving it unset gives a frontend that runs entirely on the bundled mocks, which is handy for a static demo but means no uploads and no recalculation.

## 3. Order of operations

1. **Deploy the backend** on Render. Check `https://<api>.onrender.com/health` returns `{"ok":true,"version":"..."}`.
2. **Copy the Render URL.**
3. **Deploy the frontend** on Vercel with `NEXT_PUBLIC_API_URL` set to that URL.
4. **Copy the Vercel production URL** (e.g. `https://wattscore.vercel.app`) and the project name.
5. On Render, set `ALLOWED_ORIGINS` to the Vercel URL and `VERCEL_PROJECT_NAME` to the project name (plus `VERCEL_TEAM_SLUG` if you want previews narrowed). **Save changes**: Render restarts the service with the new values. If it doesn't, use **Manual Deploy → Restart service**.
6. **Verify**, using the checklist below.

## 4. Verification checklist

Run through it in a private (incognito) window, so nothing cached hides a problem.

- [ ] `https://<api>.onrender.com/health` returns `{"ok":true,...}`.
- [ ] `https://<api>.onrender.com/demo` returns three businesses, each with `"is_synthetic": true`.
- [ ] CORS from the terminal: `curl -sI -H "Origin: https://<your-app>.vercel.app" https://<api>.onrender.com/health | grep -i access-control-allow-origin` prints your Vercel URL.
- [ ] Landing page: three business rows and the "Synthetic demo data" badge, with no "Live engine unavailable" banner once the API is awake.
- [ ] For each of Bello Supermarket, Adeyemi Print Press and Okafor Cold Room: **Overview** (press "Play 12 weeks") → **Evidence** (supermarket: the 27 Oct receipt shows ₦437,500 against a bank alert of ₦358,750) → **Fix ladder** → **Financing** (move a slider; the numbers change) → **Certificate** (Save as PDF opens the print dialog).
- [ ] **Fuel records**: the drop zone stays disabled until the consent box is ticked. Upload `backend/data/golden/receipt_printed.png`: the confirm table shows 250 L at ₦1,750. Confirm, then **Reset demo**.
- [ ] Repeat the landing and overview on a phone, or at 390 px wide in devtools.
- [ ] The browser console shows **no CORS errors** and **no `[contract]` errors**. In the Network tab, requests go to the Render URL, not `/mocks/...`.
- [ ] Optional, from your machine: `cd frontend && npm ci && API_URL=https://<api>.onrender.com npm run contract`, then check it ends with `0 failed`. It checks every endpoint against the frontend's zod schemas. It writes only to a new business it creates, and finishes by resetting the three demos.

## 5. Troubleshooting

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| Console: `blocked by CORS policy: No 'Access-Control-Allow-Origin' header` | The Vercel origin isn't allowed: `ALLOWED_ORIGINS` is missing, has a typo or a trailing slash, or the service wasn't restarted. Preview URLs need `VERCEL_PROJECT_NAME`. | Set the exact origin (scheme + host, no path, no `/` at the end), save, and restart the Render service. Test with the `curl -sI -H "Origin: ..."` command above. |
| A CORS error that appears only when the API is failing | A crash before the response. The backend adds CORS headers to its own 500s, so the real cause is in the Render logs. | Check the Render logs for the request id and the exception. |
| Requests 404 or go to the wrong host; the "Live engine unavailable" banner never clears | `NEXT_PUBLIC_API_URL` is wrong, has a trailing path, or was changed without a redeploy. | Fix the value in Vercel, then **Redeploy**. Open the Network tab to see the exact URL being called. |
| Data looks right but never changes when you move sliders | The frontend is on the bundled mocks (`NEXT_PUBLIC_API_URL` unset at build time). | Set it and redeploy. |
| "Something didn't load. Try again." and a `[contract] <path>` line in the console | The backend response doesn't match the frontend's zod schema (contract drift). | Run `npm run contract` against the deployed API. Whoever changed the contract updates `backend/app/schemas.py` and `frontend/lib/types.ts` together, then reruns `python scripts/dump_mocks.py`. |
| First request takes 30–60 s, "Waking up the engine…" banner | Render free tier cold start. | Expected. Wake it before demos (see Free tier sleep above). |
| Render build fails on `pip install` | Wrong root directory, or a Python version that doesn't match. | The root directory must be `backend`, and `PYTHON_VERSION=3.12.7`. |
| Render deploy fails its health check | Wrong start command or port. | Use `uvicorn app.main:app --host 0.0.0.0 --port $PORT`, with the health check path `/health`. |
| Vercel build fails with `Couldn't find any pages or app directory` or `next: not found` | The root directory isn't `frontend`. | Project → Settings → Root Directory = `frontend`. |
| Vercel build fails on type or lint errors | A code problem. | Reproduce locally with `cd frontend && npm ci && npm run build`. |
| Local `npm run build` fails with `Failed to fetch ... from Google Fonts` | The machine can't reach Google Fonts (seen on some WSL networks). Vercel's builders don't have this problem. | Retry on another network. It doesn't affect Vercel. |
| Upload returns **503** "Reading receipts isn't set up on this server..." | `LLM_API_KEY` isn't set on Render, or `LLM_PROVIDER` is not `aimlapi` or `anthropic`. The golden images still work. | Fix the variable on Render and restart. |
| Every upload returns **502** and the Render log says `not retryable: AuthenticationError`, `NotFoundError` or `BadRequestError` | Wrong or out-of-credit key, a model id that doesn't exist on the account, or a model that doesn't accept images or `json_schema`. | Check the key and balance in the AI/ML API dashboard, and that `LLM_MODEL` appears in `GET https://api.aimlapi.com/v1/models`. |
| Upload returns **502** "We couldn't read this one. Enter it by hand." | The model call failed twice, or returned something unusable. | The confirm table opens empty, so enter the record by hand. Check the Render logs (they hold the image hash and counts only). |
| Upload returns **429** | The model provider rate-limited the request. | Wait a minute and retry. |
| Upload returns **400** "Consent is required..." | The consent box wasn't ticked. | Tick it. The frontend sends `consent=true` only when it is ticked. |
| A judge added junk data | The in-memory store kept their changes. | Press **Reset demo** on that business, or restart the Render service. |

## 6. Local development

Backend (Python 3.12+):

```bash
python -m venv .venv && .venv/bin/pip install -r backend/requirements.txt
cd backend && ../.venv/bin/uvicorn app.main:app --reload --port 8000
# tests
cd backend && ../.venv/bin/python -m pytest -q
```

For real extraction locally, put the variables in `backend/.env` (gitignored; the backend loads it at start-up, and real environment variables win):

```bash
LLM_PROVIDER=aimlapi
LLM_BASE_URL=https://api.aimlapi.com/v1
LLM_API_KEY=...            # never commit this file
# LLM_MODEL=anthropic/claude-haiku-5-5   (the default)
```

Without a key, only the three golden images extract. Tests never load `backend/.env` and never call a model. `python scripts/cache_golden_extractions.py --live` re-reads the golden images with the live model (3 calls) and prints any value that differs from the ground truth.

Frontend (Node 20+):

```bash
cd frontend && npm ci
echo "NEXT_PUBLIC_API_URL=http://localhost:8000" > .env.local   # leave unset to run on mocks
npm run dev            # http://localhost:3000
npm run build && npx tsc --noEmit && npm run lint
```

Keeping both sides in sync:

```bash
python scripts/dump_mocks.py      # regenerates mocks/ and frontend/public/mocks/ from the engine
cd frontend && npm run contract   # with the backend running: every endpoint vs the frontend's zod schemas
```

`scripts/contract_check.mjs` needs Node 22.18 or newer, because it loads `frontend/lib/types.ts` directly. Set `API_URL` to check a deployed backend.
