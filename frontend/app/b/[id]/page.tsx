"use client";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { ArrowRight, CheckCircle2, Eye, Play, RotateCcw, Gauge } from "lucide-react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { useData, useReducedMotion } from "@/lib/use-data";
import { co2, litres, litres1, lph, naira, nairaCompact, pct, kw } from "@/lib/format";
import { cn } from "@/lib/utils";
import { useBusiness } from "@/components/business-context";
import { ControlChartView, CusumStrip } from "@/components/control-chart";
import { CountUp } from "@/components/count-up";
import { EvidenceSheet } from "@/components/evidence-sheet";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import type { ControlChart, Rung } from "@/lib/types";

const STEP_MS = 350;

function StatCard({ label, value, sub }: { label: string; value: React.ReactNode; sub?: React.ReactNode }) {
  return (
    <div className="card p-5">
      <p className="label">{label}</p>
      <p className="figure mt-1.5 text-[22px] font-semibold leading-7 text-ink">{value}</p>
      {sub && <p className="mt-0.5 text-small text-ink-2">{sub}</p>}
    </div>
  );
}

function HeadlineCard({
  chart,
  ladder,
  phase,
  onEvidence,
}: {
  chart: ControlChart;
  ladder: Rung[] | undefined;
  phase: "idle" | "watching" | "revealed";
  onEvidence: () => void;
}) {
  const flag = chart.flags[0];
  const state = chart.business.state;
  const rightSize = ladder?.find((r) => r.key === "right_size");
  const tone =
    phase === "watching" ? "watch" : flag ? "flag" : state === "oversized" ? "brand" : "ok";
  const toneCls = {
    watch: "border-line",
    flag: "border-flag/40 bg-[linear-gradient(180deg,#FFFBEB_0%,#FFFFFF_70%)]",
    ok: "border-ok/30 bg-[linear-gradient(180deg,#F0FDF4_0%,#FFFFFF_70%)]",
    brand: "border-brand/30 bg-[linear-gradient(180deg,#F0FDFA_0%,#FFFFFF_70%)]",
  }[tone];

  return (
    <div className={cn("card relative flex h-full flex-col justify-between overflow-hidden p-6", toneCls)}>
      <AnimatePresence mode="wait">
        {phase === "watching" ? (
          <motion.div key="watch" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} className="flex h-full flex-col justify-center">
            <p className="flex items-center gap-3 text-h1 text-ink-2">
              <span className="relative flex size-3">
                <span className="absolute inline-flex size-full animate-ping rounded-full bg-brand opacity-60" />
                <span className="relative inline-flex size-3 rounded-full bg-brand" />
              </span>
              Watching…
            </p>
            <p className="mt-2 text-ink-2">Each week is compared with this generator&apos;s own baseline.</p>
          </motion.div>
        ) : flag ? (
          <motion.div key="flag" initial={{ opacity: 0, x: 16 }} animate={{ opacity: 1, x: 0 }} transition={{ type: "spring", stiffness: 320, damping: 32 }}>
            <p className="text-[40px] font-semibold leading-[48px] text-ink sm:text-display">
              <CountUp value={flag.naira} format={naira} />
            </p>
            <p className="mt-2 max-w-lg text-ink-2">
              of diesel unaccounted for since week {flag.start_week} ·{" "}
              <span className="num">{litres(flag.litres)}</span> ·{" "}
              <span className="num">{co2(flag.co2_kg)}</span>. Estimated against this generator&apos;s own
              calibrated baseline.
            </p>
            <div className="mt-5 flex flex-wrap gap-2">
              <Button onClick={onEvidence}>
                <Eye /> See evidence
              </Button>
              <Button variant="secondary" asChild>
                <Link href={`/b/${chart.business.id}/ladder`}>
                  Cheapest fixes <ArrowRight />
                </Link>
              </Button>
            </div>
          </motion.div>
        ) : state === "oversized" ? (
          <motion.div key="over" initial={{ opacity: 0, x: 16 }} animate={{ opacity: 1, x: 0 }}>
            <p className="text-[40px] font-semibold leading-[48px] text-ink sm:text-display">
              {rightSize ? (
                <CountUp value={Number(rightSize.detail.litres_per_week)} format={(n) => `${Math.round(n)} L a week`} />
              ) : (
                <Skeleton className="h-12 w-64" />
              )}
            </p>
            <p className="mt-2 max-w-lg text-ink-2">
              {rightSize
                ? `burned just keeping a ${rightSize.detail.from_kva} kVA engine turning. Right-size to ${rightSize.detail.to_kva} kVA and save about ${nairaCompact(rightSize.naira_per_month ?? 0)} a month.`
                : chart.business.headline}
            </p>
            <div className="mt-5">
              <Button asChild>
                <Link href={`/b/${chart.business.id}/ladder`}>
                  See the fix ladder <ArrowRight />
                </Link>
              </Button>
            </div>
          </motion.div>
        ) : (
          <motion.div key="ok" initial={{ opacity: 0, x: 16 }} animate={{ opacity: 1, x: 0 }}>
            <p className="flex items-center gap-3 text-[40px] font-semibold leading-[48px] text-ink sm:text-display">
              <motion.span initial={{ scale: 0.4, opacity: 0 }} animate={{ scale: 1, opacity: 1 }} transition={{ type: "spring", stiffness: 400, damping: 18 }}>
                <CheckCircle2 className="size-11 text-ok" aria-hidden />
              </motion.span>
              No anomaly found
            </p>
            <p className="mt-2 max-w-lg text-ink-2">
              {chart.weeks.length} weeks within the normal band for this generator. Fuel use matches its own calibrated
              baseline of <span className="num">{lph(chart.baseline.lph)}</span>.
            </p>
          </motion.div>
        )}
      </AnimatePresence>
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
        if (!flag && chart.business.state === "clean") toast.success("No anomaly found across 12 weeks");
      }
    }, STEP_MS);
  }

  if (chartError && !chart)
    return (
      <div className="card p-8 text-center">
        <p className="text-h3">Something didn&apos;t load.</p>
        <p className="mt-1 text-ink-2">{chartError.message}</p>
      </div>
    );

  if (!chart)
    return (
      <div className="grid gap-6">
        <div className="grid gap-6 lg:grid-cols-12">
          <Skeleton className="h-[260px] rounded-card lg:col-span-7" />
          <Skeleton className="h-[260px] rounded-card lg:col-span-5" />
        </div>
        <Skeleton className="h-[480px] rounded-card" />
      </div>
    );

  const shown = Math.min(visible, n);
  const phase: "idle" | "watching" | "revealed" =
    playing && (flag ? shown < flag.detected_week : true) ? "watching" : "revealed";
  const cal = chart.calibration;
  const g = chart.generator;
  const showNoLoad = chart.business.state === "oversized" && !playing;

  return (
    <motion.div
      className="grid gap-6"
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.18, ease: "easeOut" }}
    >
      <div className="grid gap-6 lg:grid-cols-12">
        <div className="lg:col-span-7">
          <HeadlineCard chart={chart} ladder={ladder.data} phase={phase} onEvidence={() => setSheet(true)} />
        </div>
        <div className="grid gap-4 sm:grid-cols-3 lg:col-span-5 lg:grid-cols-1">
          <StatCard label="Baseline" value={lph(chart.baseline.lph)} sub={`From a ${(cal.hours_end - cal.hours_start).toFixed(0)} h brim-to-brim run`} />
          <StatCard
            label="Implied load"
            value={`${pct(cal.implied_load_pct)} of ${kw(g.rated_kw)}`}
            sub={cal.plausibility === "inside" ? "Inside the plausible range for this engine" : cal.message}
          />
          <StatCard
            label={`Fuel bought · ${chart.totals.weeks} weeks`}
            value={`${litres(chart.totals.litres_bought)}`}
            sub={<span className="figure">{nairaCompact(chart.totals.naira_spent)} spent</span>}
          />
        </div>
      </div>

      <section className="card p-4 sm:p-6" aria-labelledby="chart-title">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 id="chart-title" className="text-h3">
              Fuel intensity by week
            </h2>
            <ul className="mt-1.5 flex flex-wrap gap-x-4 gap-y-1 text-small text-ink-2">
              <li className="flex items-center gap-1.5">
                <span className="h-0.5 w-4 bg-ink" aria-hidden /> Litres per hour
              </li>
              <li className="flex items-center gap-1.5">
                <span className="h-2.5 w-4 rounded-sm bg-brand-soft" aria-hidden /> Normal band (±2σ)
              </li>
              <li className="flex items-center gap-1.5">
                <span className="w-4 border-t-[1.5px] border-dashed border-brand" aria-hidden /> Baseline{" "}
                <span className="figure font-medium text-brand">{lph(chart.baseline.lph)}</span>
              </li>
              {flag && (
                <li className="flex items-center gap-1.5">
                  <span className="size-2.5 rounded-full bg-flag" aria-hidden /> Flagged week
                </li>
              )}
            </ul>
          </div>
          <div className="flex items-center gap-2">
            <div role="radiogroup" aria-label="Chart view" className="flex rounded-md bg-surface-2 p-0.5 text-[13px]">
              {(["weekly", "trend"] as const).map((m) => (
                <button
                  key={m}
                  role="radio"
                  aria-checked={mode === m}
                  onClick={() => setMode(m)}
                  className={cn(
                    "whitespace-nowrap rounded-[8px] px-3 py-1.5 font-medium transition-colors",
                    mode === m ? "bg-surface text-ink shadow-rest" : "text-ink-2 hover:text-ink",
                  )}
                >
                  {m === "weekly" ? "Weekly" : "4-week trend"}
                </button>
              ))}
            </div>
            <Button onClick={play} disabled={playing} size="md">
              {played ? <RotateCcw /> : <Play />}
              {played ? "Replay" : `Play ${n} weeks`}
            </Button>
          </div>
        </div>

        <div className="relative mt-4">
          <ControlChartView chart={chart} visibleWeeks={shown} mode={mode} />
          <AnimatePresence>
            {showNoLoad && (
              <motion.div
                initial={{ opacity: 0, y: 6 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0 }}
                className="pointer-events-none absolute left-14 top-6 max-w-[300px] rounded-[10px] border border-brand/30 bg-surface/95 px-3 py-2 text-small shadow-rest"
              >
                <Gauge className="mr-1.5 inline size-4 text-brand" aria-hidden />
                <span className="figure font-medium text-ink">{lph(g.no_load_lph)}</span> of{" "}
                <span className="figure font-medium text-ink">{lph(chart.baseline.lph)}</span> is just keeping the engine turning.
              </motion.div>
            )}
          </AnimatePresence>
        </div>
        <div className="mt-2 border-t border-line pt-2">
          <p className="label px-1">Running total (CUSUM)</p>
          <CusumStrip chart={chart} visibleWeeks={shown} />
          <p className="px-1 text-small text-ink-2">
            Small rises add up week by week. When the running total crosses the threshold, WattScore flags it.
          </p>
        </div>
      </section>

      <div className="grid gap-6 lg:grid-cols-12">
        <section className="card p-6 lg:col-span-7" aria-labelledby="flags-title">
          <h2 id="flags-title" className="text-h3">
            Flags
          </h2>
          {chart.flags.length === 0 ? (
            <p className="mt-3 flex items-center gap-2 text-ink-2">
              <CheckCircle2 className="size-5 text-ok" aria-hidden /> No drift flagged in {n} weeks.
            </p>
          ) : (
            <ul className="mt-3 divide-y divide-line">
              {chart.flags.map((f) => (
                <li key={f.start_week}>
                  <button
                    onClick={() => setSheet(true)}
                    className="-mx-2 flex w-[calc(100%+1rem)] flex-wrap items-center justify-between gap-3 rounded-md px-2 py-3 text-left hover:bg-surface-2"
                  >
                    <span>
                      <span className="font-medium text-ink">
                        Weeks {f.start_week}–{Math.max(...chart.weeks.filter((w) => w.flagged).map((w) => w.week))}
                      </span>
                      <span className="ml-2 tabular-nums text-ink-2">
                        {litres1(f.litres)} · {naira(f.naira)}
                      </span>
                    </span>
                    <span
                      className={cn(
                        "rounded-full px-2.5 py-0.5 text-[12px] font-medium",
                        f.load_check.explained_by_load ? "bg-brand-soft text-brand" : "bg-flag-soft text-flag-ink",
                      )}
                    >
                      {f.load_check.explained_by_load ? "Load explained" : "Not explained by load or heat"}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>
        <section className="card flex flex-col justify-between gap-4 p-6 lg:col-span-5">
          <div>
            <h2 className="text-h3">What happens next</h2>
            <p className="mt-1 text-ink-2">
              {flag
                ? "Fix the waste first. It costs nothing up front, and it makes the savings a lender sees real."
                : chart.business.state === "oversized"
                  ? "The engine is far bigger than the load. Right-sizing pays back fastest."
                  : "Fuel is under control. See what clean energy the current spend could finance."}
            </p>
          </div>
          <Button variant="secondary" asChild className="self-start">
            <Link href={`/b/${id}/ladder`}>
              Open the fix ladder <ArrowRight />
            </Link>
          </Button>
        </section>
      </div>

      <EvidenceSheet flag={flag} purchases={purchases.data} open={sheet} onOpenChange={setSheet} />
    </motion.div>
  );
}
