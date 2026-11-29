# WattScore frontend

Next.js 14 (App Router) + TypeScript, Tailwind, Radix primitives (shadcn-style), Recharts, Framer Motion, zod.

## Run

```bash
npm install
npm run dev          # http://localhost:3000
```

## Data source

- `NEXT_PUBLIC_API_URL` **unset**: reads the bundled engine mocks in `public/mocks/` (copied from `/mocks`).
- `NEXT_PUBLIC_API_URL=https://<render-service>.onrender.com`: calls the live FastAPI engine. If a GET fails twice, the page falls back to the bundled mock so the demo never goes blank.

Every response is parsed with zod schemas in `lib/types.ts`, which mirror `backend/app/schemas.py` field for field.

## Deploy (Vercel)

New project from the repo, root directory `frontend/`, framework Next.js. Set `NEXT_PUBLIC_API_URL` to the Render URL, and add the Vercel URL to the API's `ALLOWED_ORIGINS`.

## Routes

| Route | Screen |
| --- | --- |
| `/` | Landing and demo picker |
| `/b/[id]` | Overview: control chart, play mode, flags, evidence sheet |
| `/b/[id]/records` | Fuel records: consented upload, confirm table, purchase checks |
| `/b/[id]/ladder` | Fix ladder, ranked by payback |
| `/b/[id]/financing` | Financing readiness with lender-term sliders |
| `/b/[id]/certificate` | Print-ready A4 certificate (Save as PDF) |
| `/privacy` | Privacy and data |

All maths happens in the engine; the frontend only formats numbers.
