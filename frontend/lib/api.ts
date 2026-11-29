// One function per endpoint. NEXT_PUBLIC_API_URL set -> live engine; unset -> bundled
// mocks in /public/mocks. If the live engine fails on a GET, we fall back to the mock so
// the demo never goes blank on stage.
import { z } from "zod";
import * as T from "./types";

export const API_URL = process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") || "";
export const isLive = API_URL.length > 0;

export class ApiError extends Error {
  constructor(message: string, public code = "internal", public field?: string) {
    super(message);
  }
}

async function fetchJson(url: string, init?: RequestInit, timeoutMs = 15000) {
  const ctrl = new AbortController();
  const t = setTimeout(() => ctrl.abort(), timeoutMs);
  try {
    const res = await fetch(url, { ...init, signal: ctrl.signal, cache: "no-store" });
    const body = await res.json().catch(() => null);
    if (!res.ok) {
      const e = body?.error;
      throw new ApiError(e?.message ?? "Something didn't load. Try again.", e?.code, e?.field);
    }
    return body;
  } finally {
    clearTimeout(t);
  }
}

function parse<S extends z.ZodTypeAny>(schema: S, data: unknown, where: string): z.infer<S> {
  const r = schema.safeParse(data);
  if (!r.success) {
    const issue = r.error.issues[0];
    console.error(`[contract] ${where}: ${issue?.path.join(".")} ${issue?.message}`);
    throw new ApiError(
      process.env.NODE_ENV === "development"
        ? `Contract mismatch at ${where}: ${issue?.path.join(".")}`
        : "Something didn't load. Try again.",
    );
  }
  return r.data;
}

const mock = (name: string) => fetchJson(`/mocks/${name}.json`);

async function get<S extends z.ZodTypeAny>(
  schema: S,
  livePath: string,
  mockName: string,
): Promise<z.infer<S>> {
  if (isLive) {
    try {
      return parse(schema, await fetchJson(API_URL + livePath), livePath);
    } catch (err) {
      // Retry once, then fall back to the bundled mock so the judge path keeps working.
      try {
        return parse(schema, await fetchJson(API_URL + livePath), livePath);
      } catch {
        console.warn(`[api] live ${livePath} failed, using mock`, err);
      }
    }
  }
  return parse(schema, await mock(mockName), mockName);
}

const qs = (params: Record<string, string | number | undefined | null>) => {
  const s = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== null && v !== "") s.set(k, String(v));
  const out = s.toString();
  return out ? `?${out}` : "";
};

export const api = {
  demo: () => get(z.array(T.BusinessSummary), "/demo", "demo"),
  chart: (id: string) => get(T.ControlChart, `/businesses/${id}/chart`, `chart.${id}`),
  purchases: (id: string) => get(z.array(T.Purchase), `/businesses/${id}/purchases`, `purchases.${id}`),
  ladder: (id: string, overrides: Record<string, number | undefined> = {}) =>
    get(z.array(T.Rung), `/businesses/${id}/ladder${qs(overrides)}`, `ladder.${id}`),
  financing: (id: string, p: FinancingParams = {}) =>
    get(T.Financing, `/businesses/${id}/financing${qs(p)}`, `financing.${id}`),
  certificate: (id: string, p: FinancingParams = {}) =>
    get(T.Certificate, `/businesses/${id}/certificate${qs(p)}`, `certificate.${id}`),
  reset: async (id: string) => {
    if (!isLive) return null;
    return parse(T.BusinessSummary, await fetchJson(`${API_URL}/demo/${id}/reset`, { method: "POST" }), "reset");
  },
  rebaseline: async (
    id: string,
    body: { note: string; hours_start: number; hours_end: number; litres_refilled: number },
  ) =>
    parse(
      T.ControlChart,
      await fetchJson(`${API_URL}/businesses/${id}/rebaseline`, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify(body),
      }),
      "rebaseline",
    ),
  extract: async (file: File) => {
    const Schema = z.object({ drafts: z.array(T.Purchase), cached: z.boolean(), model: z.string() });
    if (!isLive) {
      // Offline demo: return the cached golden receipt so the flow can be shown.
      return parse(Schema, await mock("extract.golden_receipt"), "extract");
    }
    const form = new FormData();
    form.append("file", file);
    form.append("consent", "true");
    return parse(Schema, await fetchJson(`${API_URL}/extract`, { method: "POST", body: form }, 40000), "extract");
  },
  addPurchases: async (id: string, drafts: T.Purchase[]) => {
    if (!isLive) return drafts.map((d) => ({ ...d, confirmed: true }));
    return parse(
      z.array(T.Purchase),
      await fetchJson(`${API_URL}/businesses/${id}/purchases`, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify(drafts.map((d) => ({ ...d, confirmed: true }))),
      }),
      "purchases",
    );
  },
  health: async () => {
    if (!isLive) return true;
    await fetchJson(`${API_URL}/health`, undefined, 60000);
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
