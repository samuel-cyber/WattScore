"use client";
import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { motion } from "framer-motion";
import { api, isLive, type FinancingParams } from "@/lib/api";
import { useData, useDebounced } from "@/lib/use-data";
import { naira } from "@/lib/format";
import { useBusiness } from "@/components/business-context";
import { ReadinessBadge } from "@/components/badges";
import { CoverageGauge } from "@/components/coverage-gauge";
import { CountUp } from "@/components/count-up";
import { Slider } from "@/components/ui/slider";
import { Skeleton } from "@/components/ui/skeleton";
import type { RungKeyT } from "@/lib/types";

const RUNG_LABEL: Record<RungKeyT, string> = {
  fuel_control: "Weekly fuel-control routine",
  right_size: "Right-size the generator",
  solar_daytime: "Solar for daytime load",
};

/** One line of the worked calculation: an operator margin, the line, the amount. */
function Row({ op, label, value, sub, strong }: { op?: string; label: string; value: number; sub?: React.ReactNode; strong?: boolean }) {
  return (
    <div className="grid grid-cols-[1.5rem_minmax(0,1fr)_auto] items-start gap-x-3 py-3.5">
      <span className="serif pt-0.5 text-[17px] text-ink-3" aria-hidden>
        {op}
      </span>
      <div>
        <p className={strong ? "font-semibold text-ink" : "text-ink"}>{label}</p>
        {sub && <div className="mt-0.5 text-small text-ink-2">{sub}</div>}
      </div>
      <p className={"figure shrink-0 text-right " + (strong ? "serif text-[28px] font-semibold leading-9 text-ink" : "text-[17px] font-medium text-ink")}>
        <span className={strong ? "total" : undefined}>
          <CountUp value={value} format={naira} duration={0.5} />
        </span>
      </p>
    </div>
  );
}

function SliderField({
  label,
  value,
  display,
  min,
  max,
  step,
  onChange,
}: {
  label: string;
  value: number;
  display: string;
  min: number;
  max: number;
  step: number;
  onChange: (v: number) => void;
}) {
  return (
    <div>
      <div className="flex items-center justify-between text-small">
        <span className="font-medium text-ink">{label}</span>
        <span className="figure text-ink">{display}</span>
      </div>
      <Slider className="mt-2.5" aria-label={label} value={[value]} min={min} max={max} step={step} onValueChange={([v]) => onChange(v)} />
    </div>
  );
}

function FinancingInner() {
  const { id, version } = useBusiness();
  const search = useSearchParams();
  const initialRung = (search.get("rung") as RungKeyT | null) ?? undefined;
  const [terms, setTerms] = useState<{ min_ratio: number; rate: number; tenor: number | null; rung?: RungKeyT; quote: string }>({
    min_ratio: 1.3,
    rate: 24,
    tenor: null,
    rung: initialRung,
    quote: "",
  });
  const debounced = useDebounced(terms, 250);
  const params: FinancingParams = {
    min_ratio: debounced.min_ratio,
    rate: debounced.rate,
    tenor: debounced.tenor ?? undefined,
    rung: debounced.rung,
    quote: debounced.quote ? Number(debounced.quote) : undefined,
  };
  const fin = useData(() => api.financing(id, params), [id, version, JSON.stringify(params)]);
  const f = fin.data;
  const tenorShown = terms.tenor ?? f?.tenor_months ?? 60;

  return (
    <div className="grid gap-10 lg:grid-cols-12">
      <section className="lg:col-span-7" aria-labelledby="fin-title">
        <h1 id="fin-title" className="text-[30px] font-semibold leading-9">
          Clean-energy financing readiness
        </h1>
        {!f ? (
          <div className="mt-6 space-y-3">
            <Skeleton className="h-10 w-56" />
            <Skeleton className="h-40" />
          </div>
        ) : (
          <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }}>
            <div className="mt-5">
              <ReadinessBadge readiness={f.readiness} large />
              <ul className="mt-4 space-y-1.5 text-ink-2">
                {f.reasons.map((r) => (
                  <li key={r} className="flex gap-2">
                    <span className="mt-[9px] size-1.5 shrink-0 rounded-full bg-ink-2" aria-hidden />
                    {r}
                  </li>
                ))}
              </ul>
            </div>

            <div className="mt-7 divide-y divide-line border-y border-ink/80">
              <Row
                label="Verified monthly diesel spend"
                value={f.verified_monthly_spend}
                sub={
                  <>
                    <span className="figure">{naira(f.bank_verified)}</span> bank-verified ·{" "}
                    <span className="figure">{naira(f.receipted_cash)}</span> receipted cash
                    {f.capped && (
                      <p className="mt-1 text-flag-ink">
                        Capped at <span className="figure">{naira(f.physics_cap_monthly)}</span>: claimed diesel exceeds what this generator can burn.
                      </p>
                    )}
                  </>
                }
              />
              <Row label={`Projected saving · ${RUNG_LABEL[f.chosen_rung]}`} value={f.projected_monthly_saving} sub="Per month, from the fix ladder" />
              <Row
                op="÷"
                label="Maximum affordable monthly payment"
                value={f.max_affordable_payment}
                sub={<>Saving ÷ the lender&apos;s {f.min_coverage_ratio.toFixed(2)}× minimum coverage</>}
              />
              <Row
                op="="
                label="Maximum loan principal"
                value={f.max_principal}
                strong
                sub={
                  <>
                    At <span className="figure">{f.annual_rate_pct}%</span> over <span className="figure">{f.tenor_months}</span> months
                  </>
                }
              />
            </div>

            <div className="mt-8 border border-line bg-surface p-5">
              <CoverageGauge ratio={f.coverage_ratio_at_quote} min={f.min_coverage_ratio} />
            </div>
          </motion.div>
        )}
        {fin.error && <p className="mt-4 text-small text-flag-ink">{fin.error.message}</p>}
        <p className="mt-6 text-small text-ink-2">
          WattScore doesn&apos;t approve loans or move money. It gives a lender the measured baseline a clean-energy loan needs.
        </p>
      </section>

      <aside className="card h-fit p-6 lg:sticky lg:top-6 lg:col-span-5" aria-labelledby="terms-title">
        <h2 id="terms-title" className="text-[22px] font-semibold leading-7">
          Lender terms
        </h2>
        <p className="mt-0.5 text-small text-ink-2">Illustrative lender terms. The lender sets these.</p>
        {!isLive && (
          <p className="mt-3 rounded-md bg-flag-soft px-3 py-2 text-small text-flag-ink">
            Offline demo: figures recalculate when the live engine is connected.
          </p>
        )}
        <div className="mt-6 space-y-6">
          <SliderField
            label="Minimum coverage ratio"
            value={terms.min_ratio}
            display={`${terms.min_ratio.toFixed(2)}×`}
            min={1}
            max={2}
            step={0.05}
            onChange={(v) => setTerms({ ...terms, min_ratio: v })}
          />
          <SliderField
            label="Annual interest rate"
            value={terms.rate}
            display={`${terms.rate}%`}
            min={0}
            max={40}
            step={1}
            onChange={(v) => setTerms({ ...terms, rate: v })}
          />
          <SliderField
            label="Tenor"
            value={tenorShown}
            display={`${tenorShown} months`}
            min={6}
            max={60}
            step={6}
            onChange={(v) => setTerms({ ...terms, tenor: v })}
          />
          <label className="grid gap-1.5 text-small font-medium">
            Fix to finance
            <select
              value={terms.rung ?? f?.chosen_rung ?? ""}
              onChange={(e) => setTerms({ ...terms, rung: e.target.value as RungKeyT, tenor: null })}
              className="h-10 rounded-md border border-line bg-surface px-3 text-[14px] focus:outline-none focus:ring-2 focus:ring-brand"
            >
              <option value="right_size">{RUNG_LABEL.right_size}</option>
              <option value="solar_daytime">{RUNG_LABEL.solar_daytime}</option>
            </select>
          </label>
          <label className="grid gap-1.5 text-small font-medium">
            Installer quote (₦)
            <input
              type="number"
              min={0}
              inputMode="numeric"
              placeholder="e.g. 25000000"
              value={terms.quote}
              onChange={(e) => setTerms({ ...terms, quote: e.target.value })}
              className="figure h-10 rounded-md border border-line bg-surface px-3 text-[14px] focus:outline-none focus:ring-2 focus:ring-brand"
            />
          </label>
        </div>
      </aside>
    </div>
  );
}

export default function FinancingPage() {
  return (
    <Suspense fallback={<Skeleton className="h-96 rounded-card" />}>
      <FinancingInner />
    </Suspense>
  );
}
