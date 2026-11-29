// One function per endpoint. NEXT_PUBLIC_API_URL set -> live engine; unset -> bundled
// mocks in /public/mocks. If the live engine is unreachable (network error, timeout or a
// 5xx) on a GET, we fall back to the mock so the demo never goes blank on stage. A 4xx or
// a contract mismatch is a real answer and is shown, never hidden behind a mock.
import { z } from "zod";
import * as T from "./types";

export const API_URL = process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") || "";
export const isLive = API_URL.length > 0;

const GENERIC = "Something didn't load. Try again.";

export class ApiError extends Error {
  constructor(
    message: string,
    public code: T.ErrorCodeT | "contract" | "network" = "internal",
    public field?: string,
    public status = 0,
  ) {
    super(message);
  }
  /** Worth retrying, or falling back to a mock: the engine is down, asleep or broken. */
  get transient() {
    return this.code === "network" || this.status >= 500;
  }
}

async function fetchJson(url: string, init?: RequestInit, timeoutMs = 15000) {
  const ctrl = new AbortController();
  const t = setTimeout(() => ctrl.abort(), timeoutMs);
  let res: Response;
  try {
    res = await fetch(url, { ...init, signal: ctrl.signal, cache: "no-store" });
  } catch {
    throw new ApiError("The engine didn't answer. Try again.", "network");
  } finally {
    clearTimeout(t);
  }
  const body = await res.json().catch(() => null);
  if (!res.ok) {
    const e = T.ErrorResponse.safeParse(body);
    if (e.success) throw new ApiError(e.data.error.message, e.data.error.code, e.data.error.field, res.status);
    throw new ApiError(GENERIC, res.status >= 500 ? "internal" : "not_found", undefined, res.status);
  }
  return body;
}

function parse<S extends z.ZodTypeAny>(schema: S, data: unknown, where: string): z.infer<S> {
  const r = schema.safeParse(data);
  if (!r.success) {
    const issue = r.error.issues[0];
    console.error(`[contract] ${where}: ${issue?.path.join(".")} ${issue?.message}`);
    throw new ApiError(
      process.env.NODE_ENV === "development" ? `Contract mismatch at ${where}: ${issue?.path.join(".")}` : GENERIC,
      "contract",
    );
  }
  return r.data;
}

const mock = (name: string) => fetchJson(`/mocks/${name}.json`);

async function get<S extends z.ZodTypeAny>(schema: S, livePath: string, mockName: string): Promise<z.infer<S>> {
  if (isLive) {
    try {
      return parse(schema, await fetchJson(API_URL + livePath), livePath);
    } catch (err) {
      if (!(err instanceof ApiError) || !err.transient) throw err;
      // Retry once, then fall back to the bundled mock so the judge path keeps working.
      try {
        return parse(schema, await fetchJson(API_URL + livePath), livePath);
      } catch (err2) {
        if (!(err2 instanceof ApiError) || !err2.transient) throw err2;
        console.warn(`[api] live ${livePath} unavailable, using mock`, err2);
      }
    }
  }
  return parse(schema, await mock(mockName), mockName);
}

function post<S extends z.ZodTypeAny>(schema: S, path: string, body?: unknown): Promise<z.infer<S>> {
  return fetchJson(API_URL + path, {
    method: "POST",
    headers: body === undefined ? undefined : { "content-type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  }).then((data) => parse(schema, data, path));
}

const qs = (params: Record<string, string | number | undefined | null>) => {
  const s = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== null && v !== "") s.set(k, String(v));
  const out = s.toString();
  return out ? `?${out}` : "";
};

const READ_ONLY = "This needs the live engine. The bundled demo is read-only.";
const needLive = () => {
  if (!isLive) throw new ApiError(READ_ONLY, "validation");
};

export const api = {
  demo: () => get(z.array(T.BusinessSummary), "/demo", "demo"),
  portfolio: () => get(T.Portfolio, "/portfolio", "portfolio"),
  chart: (id: string) => get(T.ControlChart, `/businesses/${id}/chart`, `chart.${id}`),
  purchases: (id: string) => get(z.array(T.Purchase), `/businesses/${id}/purchases`, `purchases.${id}`),
  ladder: (id: string, overrides: LadderOverrides = {}) =>
    get(z.array(T.Rung), `/businesses/${id}/ladder${qs(overrides)}`, `ladder.${id}`),
  financing: (id: string, p: FinancingParams = {}) =>
    get(T.Financing, `/businesses/${id}/financing${qs(p)}`, `financing.${id}`),
  certificate: (id: string, p: FinancingParams = {}) =>
    get(T.Certificate, `/businesses/${id}/certificate${qs(p)}`, `certificate.${id}`),
  reset: async (id: string) => {
    if (!isLive) return null;
    return post(T.BusinessSummary, `/demo/${id}/reset`);
  },
  createBusiness: async (body: NewBusiness) => {
    needLive();
    return post(T.BusinessSummary, "/businesses", body);
  },
  calibrate: async (id: string, body: { hours_start: number; hours_end: number; litres_refilled: number }) => {
    needLive();
    return post(T.Calibration, `/businesses/${id}/calibration`, body);
  },
  rebaseline: (id: string, body: { note: string; hours_start: number; hours_end: number; litres_refilled: number }) =>
    post(T.ControlChart, `/businesses/${id}/rebaseline`, body),
  readings: async (id: string, body: { date: string; hours: number; dip_cm?: number }) => {
    needLive();
    return post(T.ControlChart, `/businesses/${id}/readings`, body);
  },
  equipment: async (id: string, body: { date: string; description: string; kw: number }) => {
    needLive();
    return post(T.ControlChart, `/businesses/${id}/equipment`, body);
  },
  extract: async (file: File, consent: boolean) => {
    if (!isLive) {
      // Offline demo: return the cached golden receipt so the flow can be shown.
      return parse(T.ExtractResponse, await mock("extract.golden_receipt"), "extract");
    }
    const form = new FormData();
    form.append("file", file);
    form.append("consent", String(consent));
    return parse(T.ExtractResponse, await fetchJson(`${API_URL}/extract`, { method: "POST", body: form }, 40000), "extract");
  },
  addPurchases: async (id: string, drafts: T.Purchase[]) => {
    if (!isLive) return drafts.map((d) => ({ ...d, confirmed: true }));
    return post(z.array(T.Purchase), `/businesses/${id}/purchases`, drafts.map((d) => ({ ...d, confirmed: true })));
  },
  health: async () => {
    if (!isLive) return true;
    parse(T.Health, await fetchJson(`${API_URL}/health`, undefined, 60000), "health");
    return true;
  },
};

export type FinancingParams = {
  min_ratio?: number;
  rate?: number;
  tenor?: number;
  rung?: T.RungKeyT;
  quote?: number;
};

export type LadderOverrides = {
  right_size_capex?: number;
  solar_capex?: number;
  solar_cost_per_kwp?: number;
};

export type NewBusiness = {
  name: string;
  city: string;
  sector: string;
  kva: number;
  fuel_type: z.infer<typeof T.FuelType>;
  price_per_litre: number;
};
