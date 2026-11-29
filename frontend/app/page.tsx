"use client";
import Link from "next/link";
import dynamic from "next/dynamic";
import { useEffect, useState } from "react";
import { motion } from "framer-motion";
import { ArrowRight } from "lucide-react";
import { api } from "@/lib/api";
import { useData, useReducedMotion } from "@/lib/use-data";
import type { BusinessSummary } from "@/lib/types";
import { ControlChartView } from "@/components/control-chart";
import { StatusPill, SyntheticBadge } from "@/components/badges";
import { Skeleton } from "@/components/ui/skeleton";
import { Wordmark } from "@/components/wordmark";
import { EngineBanner } from "@/components/engine-banner";

const FuelColumns3D = dynamic(() => import("@/components/fuel-columns-3d"), {
  ssr: false,
  loading: () => <div className="h-full w-full animate-pulse bg-white/5" />,
});

const REPO = "https://github.com/samuel-cyber/WattScore";
const EASE = [0.16, 1, 0.3, 1] as const;

function hasWebGL() {
  try {
    const c = document.createElement("canvas");
    return !!(c.getContext("webgl2") || c.getContext("webgl"));
  } catch {
    return false;
  }
}

/** Exhibit A in 3D: twelve weeks of Bello Supermarket's fuel as columns on a ledger slab. */
function HeroModel() {
  const { data } = useData(() => api.chart("supermarket"), []);
  const reduced = useReducedMotion();
  const [gl, setGl] = useState<boolean | null>(null);
  useEffect(() => setGl(hasWebGL()), []);
  const flag = data?.flags[0];

  return (
    <figure className="relative">
      <div className="relative h-[340px] sm:h-[420px]">
        {!data || gl === null ? (
          <div className="h-full w-full animate-pulse bg-white/5" />
        ) : gl ? (
          <FuelColumns3D chart={data} reduced={reduced} />
        ) : (
          <div className="rounded-[3px] bg-surface p-3">
            <ControlChartView chart={data} visibleWeeks={99} height={300} interactive={false} />
          </div>
        )}
        {flag && (
          <motion.div
            initial={{ opacity: 0, x: 12 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ delay: 2.1, duration: 0.6, ease: EASE }}
            className="pointer-events-none absolute right-2 top-3 max-w-[220px] border-t-2 border-flag pt-2 text-[13px] leading-5 text-[#EFE7D6]/85 sm:right-4"
          >
            <span className="serif block text-[22px] font-semibold not-italic leading-7 text-flag">{`₦${Math.round(flag.naira).toLocaleString("en-NG")}`}</span>
            unaccounted for from week {flag.start_week}. The amber columns rose above the calibrated baseline.
          </motion.div>
        )}
      </div>
      <figcaption className="mt-2 flex flex-wrap items-baseline justify-between gap-2 border-t border-[#EFE7D6]/15 pt-2.5 text-small text-[#EFE7D6]/60">
        <span>
          <span className="serif font-semibold italic text-[#EFE7D6]">Exhibit A.</span> Litres per running hour, twelve weeks,
          Bello Supermarket. Hover a column.
        </span>
        <span>Synthetic demo data</span>
      </figcaption>
    </figure>
  );
}

function BusinessRow({ b, i }: { b: BusinessSummary; i: number }) {
  return (
    <motion.li
      initial={{ opacity: 0, y: 14 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, amount: 0.4 }}
      transition={{ duration: 0.5, delay: i * 0.08, ease: EASE }}
    >
      <Link
        href={`/b/${b.id}`}
        className="group relative grid grid-cols-1 gap-x-6 gap-y-1 border-b border-line py-5 transition-colors hover:bg-surface sm:grid-cols-[minmax(0,1.1fr)_minmax(0,1.6fr)_auto] sm:items-center sm:px-3"
      >
        <span>
          <span className="flex items-center gap-2.5">
            <span className="serif text-[21px] font-semibold leading-7 text-ink">{b.name}</span>
            <StatusPill state={b.state} />
          </span>
          <span className="block text-small text-ink-2">
            {b.sector} · {b.city} · {b.generator_kva} kVA
          </span>
        </span>
        <span className="text-[15px] text-ink">{b.headline}</span>
        <span className="inline-flex items-center gap-1 text-small font-semibold text-ink">
          Open the ledger <ArrowRight className="size-4 text-flag-ink transition-transform group-hover:translate-x-1" />
        </span>
      </Link>
    </motion.li>
  );
}

const HEADLINE = ["Measure", "the", "diesel", "you", "can't", "see."];

export default function Landing() {
  const { data: demo, loading } = useData(() => api.demo(), []);
  const reduced = useReducedMotion();

  return (
    <main>
      <EngineBanner />
      <section className="relative overflow-hidden bg-[#0E1330] text-[#EFE7D6]">
        {/* faint ledger rules in the hero ground */}
        <div
          aria-hidden
          className="pointer-events-none absolute inset-0 opacity-[0.07]"
          style={{ backgroundImage: "repeating-linear-gradient(0deg, #EFE7D6 0 1px, transparent 1px 32px)" }}
        />
        <div
          aria-hidden
          className="pointer-events-none absolute -right-40 top-10 size-[520px] rounded-full opacity-25 blur-3xl"
          style={{ background: "radial-gradient(circle, #F2A516 0%, transparent 65%)" }}
        />
        <div className="relative mx-auto max-w-page px-4 sm:px-8">
          <nav className="flex items-center justify-between py-4">
            <Wordmark inverse />
            <SyntheticBadge inverse />
          </nav>
          <div className="grid items-center gap-8 pb-12 pt-8 lg:grid-cols-12 lg:pb-16 lg:pt-12">
            <div className="lg:col-span-5">
              <h1 className="text-[44px] font-semibold leading-[48px] tracking-[-0.02em] sm:text-[60px] sm:leading-[62px]">
                {HEADLINE.map((w, i) => (
                  <motion.span
                    key={w + i}
                    className={"inline-block pr-[0.22em] " + (w === "see." ? "text-flag" : "")}
                    initial={reduced ? false : { opacity: 0, y: 22, filter: "blur(6px)" }}
                    animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
                    transition={{ duration: 0.7, delay: 0.08 * i, ease: EASE }}
                  >
                    {w}
                  </motion.span>
                ))}
              </h1>
              <motion.p
                initial={reduced ? false : { opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.6, delay: 0.55, ease: EASE }}
                className="mt-5 max-w-md text-[17px] leading-7 text-[#EFE7D6]/75"
              >
                WattScore calibrates a business&apos;s own generator, flags fuel drift, ranks the cheapest fixes and shows how much
                clean-energy finance the savings can carry.
              </motion.p>
              <motion.div
                initial={reduced ? false : { opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.6, delay: 0.7, ease: EASE }}
                className="mt-8 flex flex-wrap items-center gap-4"
              >
                <motion.a
                  href="#ledger"
                  whileHover={{ y: -2 }}
                  whileTap={{ y: 0, scale: 0.98 }}
                  className="inline-flex h-12 items-center gap-2 rounded-[3px] bg-flag px-6 font-semibold text-[#0E1330] shadow-[0_10px_30px_-10px_rgba(242,165,22,.7)]"
                >
                  Open a demo business <ArrowRight className="size-4" />
                </motion.a>
                <span className="text-small text-[#EFE7D6]/60">Finance track · SDG 12</span>
              </motion.div>
            </div>
            <div className="lg:col-span-7">
              <HeroModel />
            </div>
          </div>
        </div>
      </section>

      <section id="ledger" className="mx-auto max-w-page px-4 py-14 sm:px-8">
        <motion.div
          initial={{ opacity: 0, y: 10 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true }}
          transition={{ duration: 0.5, ease: EASE }}
          className="flex flex-wrap items-baseline justify-between gap-2 border-b border-ink/80 pb-3"
        >
          <h2 className="text-[28px] font-semibold leading-9">Three businesses, twelve weeks each</h2>
          <p className="text-small text-ink-2">Generator-run businesses in Lagos</p>
        </motion.div>
        <ul>
          {loading && !demo
            ? [0, 1, 2].map((i) => (
                <li key={i} className="border-b border-line py-5">
                  <Skeleton className="h-12" />
                </li>
              ))
            : demo?.map((b, i) => <BusinessRow key={b.id} b={b} i={i} />)}
        </ul>
        <p className="mt-4 text-small text-ink-2">All three businesses are synthetic demo data generated for this prototype.</p>
      </section>

      <footer className="bg-[#0E1330] text-[#EFE7D6]/70">
        <div className="mx-auto flex max-w-page flex-col gap-2 px-4 py-6 text-small sm:flex-row sm:items-center sm:justify-between sm:px-8">
          <span>Team Lagoonfront · Built for the 10Alytics Global Hackathon 2026</span>
          <span className="flex items-center gap-5">
            <Link href="/privacy" className="underline decoration-[#EFE7D6]/30 hover:text-[#EFE7D6]">
              Privacy and data
            </Link>
            <a href={REPO} className="underline decoration-[#EFE7D6]/30 hover:text-[#EFE7D6]">
              Source on GitHub
            </a>
          </span>
        </div>
      </footer>
    </main>
  );
}
