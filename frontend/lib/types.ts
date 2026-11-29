// Mirrors backend/app/schemas.py field for field. Every API response is parsed
// with these schemas, so contract drift shows up as an error, not on stage.
import { z } from "zod";

export const Scenario = z.enum(["supermarket", "print_press", "cold_room"]);
export const WeekStatus = z.enum(["ok", "insufficient_data", "input_error"]);
export const Plausibility = z.enum(["below", "inside", "above"]);
export const Readiness = z.enum(["ready", "fix_waste_first", "not_enough_data"]);
export const BusinessState = z.enum(["drift", "clean", "oversized", "new"]);
export const RungKey = z.enum(["fuel_control", "right_size", "solar_daytime"]);
export const FuelType = z.enum(["diesel", "petrol"]);
export const PurchaseSource = z.enum(["receipt", "ledger", "bank_alert", "manual"]);
export const ErrorCode = z.enum([
  "not_found",
  "validation",
  "extraction_failed",
  "insufficient_data",
  "rate_limited",
  "internal",
]);

export const BusinessSummary = z.object({
  id: z.string(),
  name: z.string(),
  city: z.string(),
  sector: z.string(),
  is_synthetic: z.boolean(),
  generator_kva: z.number(),
  headline: z.string(),
  state: BusinessState,
});

export const Generator = z.object({
  kva: z.number(),
  rated_kw: z.number(),
  power_factor: z.number(),
  fuel_type: FuelType,
  f0: z.number(),
  f1: z.number(),
  full_load_lph: z.number(),
  no_load_lph: z.number(),
});

export const Calibration = z.object({
  hours_start: z.number(),
  hours_end: z.number(),
  litres_refilled: z.number(),
  baseline_lph: z.number(),
  implied_load_kw: z.number(),
  implied_load_pct: z.number(),
  plausibility: Plausibility,
  message: z.string(),
});

export const Purchase = z.object({
  id: z.string(),
  date: z.string(),
  litres: z.number().nullable(),
  unit_price: z.number().nullable(),
  amount_paid: z.number().nullable(),
  bank_amount: z.number().nullable(),
  source: PurchaseSource,
  confidence: z.number().nullable(),
  confirmed: z.boolean(),
  check: z.object({
    hard_flag: z.boolean(),
    hard_gap_pct: z.number().nullable(),
    soft_warning: z.boolean(),
    price_vs_median_pct: z.number().nullable(),
    message: z.string().nullable(),
  }),
  image_url: z.string().nullable(),
});

export const Week = z.object({
  week: z.number(),
  start_date: z.string(),
  litres: z.number(),
  hours: z.number(),
  intensity: z.number().nullable(),
  rolling4: z.number().nullable(),
  cusum: z.number(),
  flagged: z.boolean(),
  status: WeekStatus,
  temp_c: z.number().nullable(),
});

export const Flag = z.object({
  start_week: z.number(),
  detected_week: z.number(),
  litres: z.number(),
  naira: z.number(),
  co2_kg: z.number(),
  litres_at_detection: z.number(),
  naira_at_detection: z.number(),
  load_check: z.object({
    temp_anomaly_c: z.number().nullable(),
    equipment_changes: z.array(z.string()),
    explained_by_load: z.boolean(),
  }),
  causes: z.array(z.string()),
  purchase_ids: z.array(z.string()),
});

export const ControlChart = z.object({
  business: BusinessSummary,
  generator: Generator,
  calibration: Calibration,
  baseline: z.object({ lph: z.number(), sigma: z.number(), k: z.number(), h: z.number() }),
  weeks: z.array(Week),
  flags: z.array(Flag),
  totals: z.object({ litres_bought: z.number(), naira_spent: z.number(), weeks: z.number() }),
  price_per_litre: z.number(),
});

export const Rung = z.object({
  rank: z.number(),
  key: RungKey,
  name: z.string(),
  summary: z.string(),
  capex_naira: z.number().nullable(),
  naira_per_month: z.number().nullable(),
  litres_per_month: z.number().nullable(),
  co2_kg_per_month: z.number().nullable(),
  payback_months: z.number().nullable(),
  detail: z.record(z.string(), z.union([z.number(), z.string()])),
  assumptions: z.array(z.string()),
  is_illustrative_cost: z.boolean(),
});

export const Financing = z.object({
  verified_monthly_spend: z.number(),
  bank_verified: z.number(),
  receipted_cash: z.number(),
  physics_cap_monthly: z.number(),
  capped: z.boolean(),
  chosen_rung: RungKey,
  projected_monthly_saving: z.number(),
  min_coverage_ratio: z.number(),
  annual_rate_pct: z.number(),
  tenor_months: z.number(),
  max_affordable_payment: z.number(),
  max_principal: z.number(),
  coverage_ratio_at_quote: z.number().nullable(),
  readiness: Readiness,
  reasons: z.array(z.string()),
});

export const Certificate = z.object({
  business: BusinessSummary,
  generator: Generator,
  calibration: Calibration,
  weeks: z.array(Week),
  flags: z.array(Flag),
  financing: Financing,
  ladder: z.array(Rung),
  method_notes: z.array(z.string()),
  generated_at: z.string(),
  certificate_id: z.string(),
});

// `field` is omitted (not null) when the error is not about one input.
export const ErrorResponse = z.object({
  error: z.object({ code: ErrorCode, message: z.string(), field: z.string().optional() }),
});

export const Health = z.object({ ok: z.literal(true), version: z.string() });

export const ExtractResponse = z.object({ drafts: z.array(Purchase), cached: z.boolean(), model: z.string() });

export const Portfolio = z.object({
  businesses: z.array(BusinessSummary),
  litres_identified: z.number(),
  naira_identified: z.number(),
  co2_kg_identified: z.number(),
});

export type BusinessSummary = z.infer<typeof BusinessSummary>;
export type Generator = z.infer<typeof Generator>;
export type Calibration = z.infer<typeof Calibration>;
export type Purchase = z.infer<typeof Purchase>;
export type Week = z.infer<typeof Week>;
export type Flag = z.infer<typeof Flag>;
export type ControlChart = z.infer<typeof ControlChart>;
export type Rung = z.infer<typeof Rung>;
export type Financing = z.infer<typeof Financing>;
export type Certificate = z.infer<typeof Certificate>;
export type BusinessStateT = z.infer<typeof BusinessState>;
export type ReadinessT = z.infer<typeof Readiness>;
export type RungKeyT = z.infer<typeof RungKey>;
export type ErrorCodeT = z.infer<typeof ErrorCode>;
export type ExtractResponse = z.infer<typeof ExtractResponse>;
export type Portfolio = z.infer<typeof Portfolio>;
