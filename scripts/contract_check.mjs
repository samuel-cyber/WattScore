// Contract check: call every endpoint on a running backend and parse each response with
// the frontend's own zod schemas (frontend/lib/types.ts). Also reports fields the
// backend sends that the frontend schema doesn't know about (zod strips them silently).
//
//   cd frontend && npm ci            # once, for zod
//   node scripts/contract_check.mjs  # API_URL defaults to http://localhost:8000
//
// Needs Node 22.18+ (runs the TypeScript schema file directly). Exits 1 on any failure.
// Writes go to a new business it creates; the three demos are reset at the end.

import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { z } from "../frontend/node_modules/zod/index.js";
import * as T from "../frontend/lib/types.ts";

const API = (process.env.API_URL || "http://localhost:8000").replace(/\/$/, "");
const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");
const SCENARIOS = ["supermarket", "print_press", "cold_room"];
const ORIGIN = process.env.ORIGIN || "http://localhost:3000";

let passed = 0;
const failures = [];

/** Paths present in `raw` but dropped by the schema: backend fields the frontend lacks. */
function unknownFields(raw, parsed, path = "") {
  if (Array.isArray(raw) && Array.isArray(parsed))
    return raw.flatMap((r, i) => unknownFields(r, parsed[i], `${path}[${i}]`));
  if (raw && typeof raw === "object" && parsed && typeof parsed === "object") {
    return Object.keys(raw).flatMap((k) =>
      k in parsed ? unknownFields(raw[k], parsed[k], path ? `${path}.${k}` : k) : [path ? `${path}.${k}` : k],
    );
  }
  return [];
}

async function call(label, schema, path, init = {}, expectStatus = 200) {
  let res, body;
  try {
    res = await fetch(API + path, { ...init, headers: { Origin: ORIGIN, ...(init.headers || {}) } });
    body = await res.json();
  } catch (e) {
    failures.push(`${label}: request failed (${e.message})`);
    return undefined;
  }
  if (res.status !== expectStatus) {
    failures.push(`${label}: HTTP ${res.status}, expected ${expectStatus}: ${JSON.stringify(body).slice(0, 200)}`);
    return undefined;
  }
  if (res.headers.get("access-control-allow-origin") !== ORIGIN) {
    failures.push(`${label}: no CORS header for ${ORIGIN}`);
  }
  const r = schema.safeParse(body);
  if (!r.success) {
    for (const issue of r.error.issues.slice(0, 5))
      failures.push(`${label}: ${issue.path.join(".") || "(root)"}: ${issue.message}`);
    return undefined;
  }
  const extra = unknownFields(body, r.data);
  if (extra.length) failures.push(`${label}: fields the frontend schema doesn't know: ${extra.slice(0, 5).join(", ")}`);
  else passed += 1;
  return r.data;
}

const json = (body) => ({ method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) });
const List = (s) => z.array(s);

// --- read-only endpoints, every scenario -----------------------------------------------
await call("GET /health", T.Health, "/health");
await call("GET /demo", List(T.BusinessSummary), "/demo");
await call("GET /portfolio", T.Portfolio, "/portfolio");

for (const id of SCENARIOS) {
  await call(`chart ${id}`, T.ControlChart, `/businesses/${id}/chart`);
  await call(`purchases ${id}`, List(T.Purchase), `/businesses/${id}/purchases`);
  await call(`ladder ${id}`, List(T.Rung), `/businesses/${id}/ladder`);
  await call(`ladder ${id} with quotes`, List(T.Rung), `/businesses/${id}/ladder?right_size_capex=5000000&solar_capex=30000000`);
  await call(`ladder ${id} solar cost/kWp`, List(T.Rung), `/businesses/${id}/ladder?solar_cost_per_kwp=900000`);
  await call(`financing ${id}`, T.Financing, `/businesses/${id}/financing`);
  for (const rung of ["right_size", "solar_daytime"]) {
    await call(
      `financing ${id} ${rung} with terms`,
      T.Financing,
      `/businesses/${id}/financing?min_ratio=1.5&rate=20&tenor=36&rung=${rung}&quote=4000000`,
    );
  }
  await call(`certificate ${id}`, T.Certificate, `/businesses/${id}/certificate`);
  await call(`certificate ${id} with terms`, T.Certificate, `/businesses/${id}/certificate?rate=18&tenor=48`);
}

// --- extraction ------------------------------------------------------------------------
for (const name of ["receipt_printed.png", "bank_alert.png", "ledger_handwritten.png"]) {
  const form = new FormData();
  form.append("file", new Blob([readFileSync(join(ROOT, "backend/data/golden", name))], { type: "image/png" }), name);
  form.append("consent", "true");
  const r = await call(`extract ${name}`, T.ExtractResponse, "/extract", { method: "POST", body: form });
  if (r && !r.cached) failures.push(`extract ${name}: expected a cached golden result`);
}
{
  const form = new FormData();
  form.append("file", new Blob([Buffer.from("x")], { type: "image/png" }), "x.png");
  await call("extract without consent -> 400", T.ErrorResponse, "/extract", { method: "POST", body: form }, 400);
}

// --- errors ------------------------------------------------------------------------------
await call("unknown business -> 404", T.ErrorResponse, "/businesses/nope/chart", {}, 404);
await call("bad query -> 422", T.ErrorResponse, "/businesses/supermarket/financing?rate=-1", {}, 422);
await call("bad rung -> 422", T.ErrorResponse, "/businesses/supermarket/financing?rung=wind", {}, 422);

// --- writes, on a new business ------------------------------------------------------------
const created = await call(
  "POST /businesses",
  T.BusinessSummary,
  "/businesses",
  json({ name: "Contract Check Shop", city: "Lagos", sector: "retail", kva: 20, fuel_type: "diesel", price_per_litre: 1750 }),
);
if (created) {
  const id = created.id;
  await call("new business chart before calibration -> 409", T.ErrorResponse, `/businesses/${id}/chart`, {}, 409);
  await call("calibration", T.Calibration, `/businesses/${id}/calibration`, json({ hours_start: 100, hours_end: 104, litres_refilled: 12 }));
  await call("calibration bad -> 422", T.ErrorResponse, `/businesses/${id}/calibration`, json({ hours_start: 104, hours_end: 100, litres_refilled: 12 }), 422);
  await call("readings", T.ControlChart, `/businesses/${id}/readings`, json({ date: "2026-11-02", hours: 50, dip_cm: 40 }));
  await call("equipment", T.ControlChart, `/businesses/${id}/equipment`, json({ date: "2026-11-03", description: "Chest freezer", kw: 0.4 }));
  const draft = {
    id: "draft-check-0", date: "2026-11-04", litres: 100, unit_price: 1750, amount_paid: 175000, bank_amount: 175000,
    source: "receipt", confidence: 0.95, confirmed: false, image_url: null,
    check: { hard_flag: false, hard_gap_pct: null, soft_warning: false, price_vs_median_pct: null, message: null },
  };
  await call("POST purchases", List(T.Purchase), `/businesses/${id}/purchases`, json([draft]));
  await call("POST purchases empty -> 422", T.ErrorResponse, `/businesses/${id}/purchases`, json([]), 422);
  await call("rebaseline", T.ControlChart, `/businesses/${id}/rebaseline`, json({ note: "Serviced", hours_start: 200, hours_end: 204, litres_refilled: 11 }));
  await call("ladder new business", List(T.Rung), `/businesses/${id}/ladder`);
  await call("financing new business", T.Financing, `/businesses/${id}/financing`);
}

// Writes on a demo, then reset restores it.
await call("readings on supermarket", T.ControlChart, "/businesses/supermarket/readings", json({ date: "2026-11-28", hours: 70 }));
for (const id of SCENARIOS) await call(`reset ${id}`, T.BusinessSummary, `/demo/${id}/reset`, { method: "POST" });
await call("reset unknown -> 404", T.ErrorResponse, "/demo/nope/reset", { method: "POST" }, 404);

// --- report --------------------------------------------------------------------------------
console.log(`contract check against ${API}: ${passed} passed, ${failures.length} failed`);
for (const f of failures) console.log(`  FAIL ${f}`);
process.exit(failures.length ? 1 : 0);
