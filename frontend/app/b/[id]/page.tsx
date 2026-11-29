"use client";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { ArrowRight, Play, RotateCcw } from "lucide-react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { useData, useReducedMotion } from "@/lib/use-data";
import { co2, litres, litres1, lph, naira, nairaCompact, pct, kw, shortDate } from "@/lib/format";
import { cn } from "@/lib/utils";
import { useBusiness } from "@/components/business-context";
import { ControlChartView, CusumStrip } from "@/components/control-chart";
import { CountUp } from "@/components/count-up";
import { EvidenceSheet } from "@/components/evidence-sheet";
import { Tickmark } from "@/components/badges";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import type { ControlChart, Rung, Week } from "@/lib/types";

const STEP_MS = 350;

/** The headline, written as an auditor's finding: one sentence, the total double-ruled. */
function Statement({
  chart,
  ladder,
  phase,
  shown,
  onEvidence,
}: {
  chart: ControlChart;
  ladder: Rung[] | undefined;
  phase: "watching" | "revealed";
  shown: number;
  onEvidence: () => void;
}) {
  const flag = chart.flags[0];
  const state = chart.business.state;
  const rightSize = ladder?.find((r) => r.key === "right_size");
  const big = "serif text-[34px] leading-[42px] sm:text-[44px] sm:leading-[54px] font-semibold tracking-[-0.015em] text-ink";

  return (
    <section aria-live="polite" className="min-h-[188px]">
      <AnimatePresence mode="wait">
        {phase === "watching" ? (
          <motion.div key="watch" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
            <p className={cn(big, "italic text-ink-2")}>
              Checking week <span className="figure not-italic text-ink">{shown}</span> of {chart.weeks.length}…
            </p>
            <p className="mt-3 max-w-2xl text-ink-2">Each week is compared with this generator&apos;s own calibrated baseline.</p>
          </motion.div>
        ) : flag ? (
          <motion.div key="flag" initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.35, ease: [0.16, 1, 0.3, 1] }}>
            <p className={big}>
              <span className="total figure text-flag-ink">
                <CountUp value={flag.naira} format={naira} />
              </span>{" "}
              of diesel is unaccounted for since week {flag.start_week}.
            </p>
            <p className="mt-3 max-w-2xl text-ink-2">
              That is <span className="num">{litres(flag.litres)}</span> and <span className="num">{co2(flag.co2_kg)}</span> above
              this generator&apos;s calibrated baseline, flagged in week {flag.detected_week}.{" "}
              {flag.load_check.explained_by_load
                ? "The load check explains it: more equipment or heat."
                : "Neither new equipment nor hotter weather explains it."}
            </p>
            <div className="mt-6 flex flex-wrap gap-2">
              <Button onClick={onEvidence}>See the evidence</Button>
              <Button variant="secondary" asChild>
                <Link href={`/b/${chart.business.id}/ladder`}>
                  Cheapest fixes <ArrowRight />
                </Link>
              </Button>
            </div>
          </motion.div>
        ) : state === "oversized" ? (
          <motion.div key="over" initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }}>
            <p className={big}>
              {rightSize ? (
                <span className="total figure text-brand">
                  <CountUp value={Number(rightSize.detail.litres_per_week)} format={(n) => `${Math.round(n)} L`} />
                </span>
              ) : (
                <Skeleton className="inline-block h-10 w-28 align-middle" />
              )}{" "}
              a week is burned just keeping a {chart.generator.kva} kVA engine turning.
            </p>
            <p className="mt-3 max-w-2xl text-ink-2">
              {rightSize
                ? <>The load is {pct(chart.calibration.implied_load_pct)} of what this engine can deliver. Right-sizing to {rightSize.detail.to_kva} kVA saves about <span className="num">{nairaCompact(rightSize.naira_per_month ?? 0)}</span> a month.</>
                : chart.business.headline}
            </p>
            <div className="mt-6">
              <Button asChild>
                <Link href={`/b/${chart.business.id}/ladder`}>
                  See the fix ladder <ArrowRight />
                </Link>
              </Button>
            </div>
          </motion.div>
        ) : (
          <motion.div key="ok" initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }}>
            <p className={cn(big, "flex flex-wrap items-baseline gap-x-3")}>
              <span>No anomaly found in {chart.weeks.length} weeks.</span>
            </p>
            <p className="mt-3 max-w-2xl text-ink-2">
              Every week sits inside the normal band for this generator. Fuel use matches its calibrated baseline of{" "}
              <span className="num">{lph(chart.baseline.lph)}</span>.
            </p>
          </motion.div>
        )}
      </AnimatePresence>
    </section>
  );
}

function Fact({ label, value, sub }: { label: string; value: React.ReactNode; sub?: React.ReactNode }) {
  return (
    <div className="py-4 sm:px-6 sm:first:pl-0">
      <dt className="label">{label}</dt>
      <dd className="figure mt-1 text-[22px] font-medium leading-7 text-ink">{value}</dd>
      {sub && <dd className="mt-0.5 text-small text-ink-2">{sub}</dd>}
    </div>
  );
}

/** The signature: the twelve weeks as a ledger, each row ticked by the auditor or circled. */
function WeekLedger({ chart, shown, onFlag }: { chart: ControlChart; shown: number; onFlag: () => void }) {
  const { lph: base, sigma } = chart.baseline;
  const upper = base + 2 * sigma;
  const detected = chart.flags[0]?.detected_week;
  const mark = (w: Week) =>
    w.status === "input_error" ? "error" : w.status === "insufficient_data" ? "missing" : w.week === detected ? "flag" : w.flagged ? "above" : (w.intensity ?? 0) > upper ? "above" : "tick";

  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[640px] text-left text-[14px]">
        <caption className="sr-only">Weekly fuel ledger</caption>
        <thead>
          <tr className="border-b border-ink/80 text-[12px] text-ink-2">
            <th scope="col" className="w-10 py-2 font-medium">
              <span className="sr-only">Check</span>
            </th>
            <th scope="col" className="py-2 font-medium">Week</th>
            <th scope="col" className="py-2 font-medium">Starting</th>
            <th scope="col" className="py-2 text-right font-medium">Litres</th>
            <th scope="col" className="py-2 text-right font-medium">Hours</th>
            <th scope="col" className="py-2 text-right font-medium">L/h</th>
            <th scope="col" className="py-2 text-right font-medium">vs baseline</th>
            <th scope="col" className="py-2 text-right font-medium">Running total</th>
            <th scope="col" className="w-36 py-2 pl-4 font-medium">Note</th>
          </tr>
        </thead>
        <tbody className="figure">
          {chart.weeks.map((w) => {
            const visible = w.week <= shown;
            const raw = w.intensity != null ? w.intensity - base : null;
            const diff = raw != null && Math.abs(raw) < 0.005 ? 0 : raw;
            const k = mark(w);
            return (
              <tr
                key={w.week}
                className={cn(
                  "border-b border-line transition-opacity duration-300",
                  !visible && "opacity-0",
                  w.flagged && "bg-flag-soft/35",
                )}
              >
                <td className="py-1.5">{visible && <Tickmark kind={k} />}</td>
                <td className="py-1.5 font-medium">{w.week}</td>
                <td className="py-1.5 text-ink-2">{shortDate(w.start_date)}</td>
                <td className="py-1.5 text-right">{litres1(w.litres).replace(" L", "")}</td>
                <td className="py-1.5 text-right">{w.hours.toFixed(0)}</td>
                <td className={cn("py-1.5 text-right font-medium", w.flagged && "text-flag-ink")}>{w.intensity?.toFixed(2) ?? "—"}</td>
                <td className={cn("py-1.5 text-right", diff != null && diff > 0 ? "text-ink" : "text-ink-2")}>
                  {diff == null ? "—" : `${diff > 0 ? "+" : diff < 0 ? "−" : ""}${Math.abs(diff).toFixed(2)}`}
                </td>
                <td className="py-1.5 text-right">{w.cusum.toFixed(1)}</td>
                <td className="py-1.5 pl-4 font-sans text-[13px]">
                  {visible && w.week === detected ? (
                    <button onClick={onFlag} className="serif font-semibold italic text-flag-ink underline decoration-flag/40 underline-offset-4 hover:decoration-flag">
                      flagged: see evidence
                    </button>
                  ) : visible && w.status === "input_error" ? (
                    <span className="text-error">input error</span>
                  ) : visible && w.status === "insufficient_data" ? (
                    <span className="text-ink-3">missing hours</span>
                  ) : null}
                </td>
              </tr>
            );
          })}
        </tbody>
        <tfoot className="figure">
          <tr className="text-[14px]">
            <td />
            <td colSpan={2} className="pt-2 font-sans font-medium">
              {chart.totals.weeks} weeks
            </td>
            <td className="pt-2 text-right font-semibold">
              <span className="total">{Math.round(chart.totals.litres_bought).toLocaleString("en-NG")}</span>
            </td>
            <td className="pt-2 text-right font-semibold">
              <span className="total">{Math.round(chart.weeks.reduce((s, w) => s + w.hours, 0)).toLocaleString("en-NG")}</span>
            </td>
            <td colSpan={4} className="pt-2 pl-4 text-right font-sans text-small text-ink-2">
              Baseline {lph(base)} · alert when the running total passes {chart.baseline.h}
            </td>
          </tr>
        </tfoot>
      </table>
    </div>
  );
}

export default function Overview() {
  const { id, chart, chartError, version } = useBusiness();
  const purchases = useData(() => api.purchases(id), [id, version]);
  const ladder = useData(() => api.ladder(id), [id, version]);
  const reduced = useReducedMotion();
  const n = chart?.weeks.length ?? 12;
  const [visible, setVisible] = useState(99);
  const [playing, setPlaying] = useState(false);
  const [played, setPlayed] = useState(false);
  const [mode, setMode] = useState<"weekly" | "trend">("weekly");
  const [sheet, setSheet] = useState(false);
  const timer = useRef<ReturnType<typeof setInterval>>();
  const flag = chart?.flags[0];

  useEffect(() => () => clearInterval(timer.current), []);
  useEffect(() => {
    setVisible(99);
    setPlaying(false);
    setPlayed(false);
  }, [id]);

  function play() {
    if (!chart) return;
    clearInterval(timer.current);
    if (reduced) {
      setVisible(n);
      setPlayed(true);
      return;
    }
    setVisible(1);
    setPlaying(true);
    let v = 1;
    timer.current = setInterval(() => {
      v += 1;
      setVisible(v);
      if (flag && v === flag.detected_week) {
        toast.warning(`Drift detected in week ${flag.detected_week}`, {
          description: `${naira(flag.naira_at_detection)} above baseline so far.`,
        });
      }
      if (v >= n) {
        clearInterval(timer.current);
        setPlaying(false);
        setPlayed(true);
        if (!flag && chart.business.state === "clean") toast.success(`No anomaly found across ${n} weeks`);
      }
    }, STEP_MS);
  }

  if (chartError && !chart)
    return (
      <div className="border-y border-line py-10 text-center">
        <p className="serif text-h2">Something didn&apos;t load.</p>
        <p className="mt-1 text-ink-2">{chartError.message}</p>
      </div>
    );

  if (!chart)
    return (
      <div className="grid gap-6">
        <Skeleton className="h-28 max-w-3xl" />
        <Skeleton className="h-20" />
        <Skeleton className="h-[420px]" />
      </div>
    );

  const shown = Math.min(visible, n);
  const phase: "watching" | "revealed" = playing && (flag ? shown < flag.detected_week : true) ? "watching" : "revealed";
  const cal = chart.calibration;
  const g = chart.generator;
  const showNoLoad = chart.business.state === "oversized" && !playing;

  return (
    <div className="grid min-w-0 grid-cols-[minmax(0,1fr)] gap-10">
      <Statement chart={chart} ladder={ladder.data} phase={phase} shown={shown} onEvidence={() => setSheet(true)} />

      <dl className="grid divide-line border-y border-line sm:grid-cols-3 sm:divide-x">
        <Fact label="Calibrated baseline" value={lph(chart.baseline.lph)} sub={`From a ${(cal.hours_end - cal.hours_start).toFixed(0)} h brim-to-brim refill`} />
        <Fact
          label="Implied load"
          value={`${pct(cal.implied_load_pct)} of ${kw(g.rated_kw)}`}
          sub={cal.plausibility === "inside" ? "Plausible for this engine" : cal.message}
        />
        <Fact
          label={`Fuel bought, ${chart.totals.weeks} weeks`}
          value={litres(chart.totals.litres_bought)}
          sub={<span className="figure">{naira(chart.totals.naira_spent)} paid</span>}
        />
      </dl>

      <section aria-labelledby="chart-title">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <h2 id="chart-title" className="serif text-[24px] font-semibold leading-8">
              Fuel intensity by week
            </h2>
            <ul className="mt-2 flex flex-wrap gap-x-5 gap-y-1 text-small text-ink-2">
              <li className="flex items-center gap-1.5">
                <span className="h-0.5 w-4 bg-ink" aria-hidden /> Litres per running hour
              </li>
              <li className="flex items-center gap-1.5">
                <span className="h-2.5 w-4 bg-brand-soft" aria-hidden /> Normal band
              </li>
              <li className="flex items-center gap-1.5">
                <span className="w-4 border-t-[1.5px] border-dashed border-brand" aria-hidden /> Baseline <span className="num">{lph(chart.baseline.lph)}</span>
              </li>
              {flag && (
                <li className="flex items-center gap-1.5">
                  <Tickmark kind="flag" className="size-4" /> Detection
                </li>
              )}
            </ul>
          </div>
          <div className="flex items-center gap-2">
            <div role="radiogroup" aria-label="Chart view" className="flex rounded-[3px] border border-line text-[13px]">
              {(["weekly", "trend"] as const).map((m) => (
                <button
                  key={m}
                  role="radio"
                  aria-checked={mode === m}
                  onClick={() => setMode(m)}
                  className={cn(
                    "whitespace-nowrap px-3 py-1.5 font-medium transition-colors first:border-r first:border-line",
                    mode === m ? "bg-ink text-[#efe7d6]" : "text-ink-2 hover:bg-surface-2 hover:text-ink",
                  )}
                >
                  {m === "weekly" ? "Weekly" : "4-week trend"}
                </button>
              ))}
            </div>
            <Button onClick={play} disabled={playing}>
              {played ? <RotateCcw /> : <Play />}
              {played ? "Replay" : `Play ${n} weeks`}
            </Button>
          </div>
        </div>

        <div className="relative mt-5 border-t border-ink/80 pt-4">
          <ControlChartView chart={chart} visibleWeeks={shown} mode={mode} />
          <AnimatePresence>
            {showNoLoad && (
              <motion.p
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                exit={{ opacity: 0 }}
                className="serif pointer-events-none absolute left-16 top-6 max-w-[320px] bg-surface/90 text-[15px] italic leading-6 text-brand"
              >
                <span className="figure font-semibold not-italic">{lph(g.no_load_lph)}</span> of{" "}
                <span className="figure font-semibold not-italic">{lph(chart.baseline.lph)}</span> is spent just keeping the engine turning.
              </motion.p>
            )}
          </AnimatePresence>
        </div>
        <div className="mt-1 border-t border-line pt-2">
          <CusumStrip chart={chart} visibleWeeks={shown} />
          <p className="text-small text-ink-2">
            <span className="font-medium text-ink">Running total.</span> Small rises add up week by week. When the total crosses
            the threshold, WattScore flags it.
          </p>
        </div>
      </section>

      <section aria-labelledby="ledger-title">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h2 id="ledger-title" className="serif text-[24px] font-semibold leading-8">
            Weekly ledger
          </h2>
          <p className="flex items-center gap-3 text-small text-ink-2">
            <span className="flex items-center gap-1">
              <Tickmark kind="tick" className="size-4" /> within band
            </span>
            <span className="flex items-center gap-1">
              <Tickmark kind="above" className="size-4" /> above band
            </span>
            <span className="flex items-center gap-1">
              <Tickmark kind="flag" className="size-4" /> flagged
            </span>
          </p>
        </div>
        <div className="mt-3">
          <WeekLedger chart={chart} shown={shown} onFlag={() => setSheet(true)} />
        </div>
      </section>

      <section className="flex flex-wrap items-center justify-between gap-4 border-t border-ink/80 pt-5">
        <p className="max-w-2xl text-ink-2">
          {flag
            ? "Next: fix the waste first. It costs nothing up front, and it makes the savings a lender sees real."
            : chart.business.state === "oversized"
              ? "Next: the engine is far bigger than the load. Right-sizing pays back fastest."
              : "Next: fuel is under control. See what clean energy the current spend could finance."}
        </p>
        <Button variant="secondary" asChild>
          <Link href={`/b/${id}/ladder`}>
            Open the fix ladder <ArrowRight />
          </Link>
        </Button>
      </section>

      <EvidenceSheet flag={flag} purchases={purchases.data} open={sheet} onOpenChange={setSheet} />
    </div>
  );
}
