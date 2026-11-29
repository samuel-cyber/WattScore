"use client";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { motion } from "framer-motion";
import { ArrowRight, ChevronDown, Info } from "lucide-react";
import { api, isLive } from "@/lib/api";
import { useData } from "@/lib/use-data";
import { co2, months, naira, litres } from "@/lib/format";
import { cn } from "@/lib/utils";
import { useBusiness } from "@/components/business-context";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import type { Rung } from "@/lib/types";

const OVERRIDE_PARAM: Record<Rung["key"], string | null> = {
  fuel_control: null,
  right_size: "right_size_capex",
  solar_daytime: "solar_capex",
};

function Figure({ label, value, accent }: { label: string; value: string; accent?: boolean }) {
  return (
    <div>
      <p className="label">{label}</p>
      <p className={cn("figure mt-1 text-[17px] font-semibold", accent ? "text-brand" : "text-ink")}>{value}</p>
    </div>
  );
}

function LadderRung({
  rung,
  i,
  maxPayback,
  onUse,
  onQuote,
}: {
  rung: Rung;
  i: number;
  maxPayback: number;
  onUse: () => void;
  onQuote: (n: number) => void;
}) {
  const [open, setOpen] = useState(false);
  const [quote, setQuote] = useState("");
  const saving = rung.naira_per_month ?? 0;
  const immediate = rung.capex_naira === 0 && saving > 0;
  const noSaving = rung.capex_naira === 0 && saving === 0;
  const width = rung.payback_months != null && maxPayback > 0 ? Math.max(3, (rung.payback_months / maxPayback) * 100) : 0;

  return (
    <motion.li
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.2, delay: i * 0.06 }}
      className="relative pl-12 sm:pl-14"
    >
      <span className="figure absolute left-0 top-6 z-10 flex size-9 items-center justify-center rounded-full border-2 border-brand bg-surface text-[15px] font-semibold text-brand sm:size-10">
        {rung.rank}
      </span>
      <article className="card p-5 transition-shadow duration-150 hover:shadow-raised sm:p-6">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div className="min-w-0">
            <h2 className="text-h3">{rung.name}</h2>
            <p className="mt-0.5 text-ink-2">{rung.summary}</p>
          </div>
          {rung.is_illustrative_cost && (
            <span className="rounded-full bg-surface-2 px-2.5 py-0.5 text-[12px] font-medium text-ink-2">
              Illustrative cost, replace with a real quote
            </span>
          )}
        </div>

        <div className="mt-5 grid grid-cols-2 gap-4 sm:grid-cols-4">
          <Figure label="Upfront cost" value={rung.capex_naira == null ? "Needs a quote" : rung.capex_naira === 0 ? "₦0" : naira(rung.capex_naira)} />
          <Figure label="Saving / month" value={rung.naira_per_month == null ? "—" : naira(rung.naira_per_month)} accent={saving > 0} />
          <Figure
            label="Payback"
            value={immediate ? "Immediately" : rung.payback_months == null ? "—" : months(rung.payback_months)}
          />
          <Figure label="CO₂ / month" value={rung.co2_kg_per_month == null ? "—" : co2(rung.co2_kg_per_month)} />
        </div>

        <div className="mt-4">
          {immediate ? (
            <p className="text-small font-medium text-ok">Pays back immediately: no upfront cost.</p>
          ) : noSaving ? (
            <p className="text-small text-ink-2">No saving claimed right now. Keep logging to stay this way.</p>
          ) : rung.payback_months != null ? (
            <div className="flex items-center gap-3">
              <div className="h-2 flex-1 overflow-hidden rounded-full bg-surface-2">
                <motion.div
                  className="h-full rounded-full bg-brand"
                  initial={{ width: 0 }}
                  animate={{ width: `${width}%` }}
                  transition={{ duration: 0.5, delay: 0.15 + i * 0.06, ease: "easeOut" }}
                />
              </div>
              {"payback_months_low" in rung.detail && (
                <span className="figure text-small text-ink-2">
                  range {Number(rung.detail.payback_months_low).toFixed(1)}–{Number(rung.detail.payback_months_high).toFixed(1)} mo
                </span>
              )}
            </div>
          ) : null}
        </div>

        {rung.capex_naira == null && OVERRIDE_PARAM[rung.key] && (
          <form
            className="mt-4 flex flex-wrap items-center gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              if (quote) onQuote(Number(quote));
            }}
          >
            <label className="text-small font-medium" htmlFor={`q-${rung.key}`}>
              Enter an installer quote (₦)
            </label>
            <input
              id={`q-${rung.key}`}
              type="number"
              min={0}
              value={quote}
              onChange={(e) => setQuote(e.target.value)}
              className="figure h-9 w-40 rounded-md border border-line px-3 text-[14px] focus:outline-none focus:ring-2 focus:ring-brand"
            />
            <Button size="sm" type="submit">
              Update
            </Button>
          </form>
        )}

        <div className="mt-5 flex flex-wrap items-center justify-between gap-3 border-t border-line pt-4">
          <button
            onClick={() => setOpen((o) => !o)}
            aria-expanded={open}
            className="inline-flex items-center gap-1.5 text-small font-medium text-ink-2 hover:text-ink"
          >
            <Info className="size-4" /> Assumptions
            <ChevronDown className={cn("size-4 transition-transform", open && "rotate-180")} />
          </button>
          {rung.key !== "fuel_control" && (
            <Button variant="link" onClick={onUse}>
              Use for financing <ArrowRight />
            </Button>
          )}
        </div>
        {open && (
          <ul className="mt-3 list-disc space-y-1 pl-5 text-small text-ink-2">
            {rung.assumptions.map((a) => (
              <li key={a}>{a}</li>
            ))}
            {rung.litres_per_month != null && rung.litres_per_month > 0 && <li>Saves about {litres(rung.litres_per_month)} of diesel a month.</li>}
          </ul>
        )}
      </article>
    </motion.li>
  );
}

export default function LadderPage() {
  const { id, version } = useBusiness();
  const router = useRouter();
  const [overrides, setOverrides] = useState<Record<string, number>>({});
  const ladder = useData(() => api.ladder(id, overrides), [id, version, JSON.stringify(overrides)]);
  const rungs = ladder.data;
  const maxPayback = Math.max(0, ...(rungs ?? []).map((r) => r.payback_months ?? 0));

  return (
    <div className="mx-auto max-w-3xl">
      <h1 className="text-h1">Cheapest fixes first</h1>
      <p className="mt-1 text-ink-2">Ranked by payback. Waste is fixed before anything is financed.</p>
      {!isLive && Object.keys(overrides).length > 0 && (
        <p className="mt-3 rounded-md bg-surface-2 px-3 py-2 text-small text-ink-2">Quotes recalculate on the live engine.</p>
      )}

      {ladder.error && !rungs ? (
        <div className="card mt-8 p-6 text-ink-2">{ladder.error.message}</div>
      ) : !rungs ? (
        <div className="mt-8 space-y-6">
          {[0, 1, 2].map((i) => (
            <Skeleton key={i} className="h-56 rounded-card" />
          ))}
        </div>
      ) : (
        <ol className="relative mt-8 space-y-6 before:absolute before:bottom-8 before:left-[17px] before:top-8 before:w-0.5 before:bg-line sm:before:left-[19px]">
          {rungs.map((r, i) => (
            <LadderRung
              key={r.key}
              rung={r}
              i={i}
              maxPayback={maxPayback}
              onUse={() => router.push(`/b/${id}/financing?rung=${r.key}`)}
              onQuote={(n) => {
                const p = OVERRIDE_PARAM[r.key];
                if (p) setOverrides((o) => ({ ...o, [p]: n }));
              }}
            />
          ))}
        </ol>
      )}
    </div>
  );
}
