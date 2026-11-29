"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { motion } from "framer-motion";
import { ArrowRight, FolderGit2 } from "lucide-react";
import { api } from "@/lib/api";
import { useData, useReducedMotion } from "@/lib/use-data";
import type { ControlChart } from "@/lib/types";
import { ControlChartView, Sparkline } from "@/components/control-chart";
import { StatusPill, SyntheticBadge } from "@/components/badges";
import { Skeleton } from "@/components/ui/skeleton";
import { Wordmark } from "@/components/wordmark";
import { EngineBanner } from "@/components/engine-banner";

const REPO = "https://github.com/samuel-cyber/WattScore";

function HeroChart() {
  const { data } = useData(() => api.chart("supermarket"), []);
  const reduced = useReducedMotion();
  const [visible, setVisible] = useState(1);
  useEffect(() => {
    if (!data) return;
    if (reduced) return setVisible(data.weeks.length);
    const n = data.weeks.length;
    const id = setInterval(() => setVisible((v) => (v >= n + 6 ? 1 : v + 1)), 450);
    return () => clearInterval(id);
  }, [data, reduced]);
  if (!data) return <Skeleton className="h-[280px] w-full bg-white/10" />;
  return (
    <div className="rounded-card bg-surface p-3 pt-4 shadow-raised">
      <div className="flex items-center justify-between px-2 pb-1">
        <span className="label">Fuel intensity by week</span>
        <span className="text-small text-ink-2">{data.business.name}</span>
      </div>
      <ControlChartView chart={data} visibleWeeks={Math.min(visible, data.weeks.length)} height={260} interactive={false} />
    </div>
  );
}

function BusinessCard({ id, i }: { id: string; i: number }) {
  const { data, error } = useData<ControlChart>(() => api.chart(id), [id]);
  if (error) return null;
  if (!data) return <Skeleton className="h-[188px] rounded-card" />;
  const b = data.business;
  return (
    <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.18, delay: 0.04 * i }}>
      <Link
        href={`/b/${b.id}`}
        className="group card flex h-full flex-col gap-4 p-6 transition-[transform,box-shadow] duration-150 hover:-translate-y-0.5 hover:shadow-raised"
      >
        <div className="flex items-start justify-between gap-3">
          <div>
            <h3 className="text-h3 text-ink">{b.name}</h3>
            <p className="text-small text-ink-2">
              {b.sector} · {b.city}
            </p>
          </div>
          <StatusPill state={b.state} />
        </div>
        <p className="text-body font-medium text-ink">{b.headline}</p>
        <div className="mt-auto flex items-end justify-between">
          <Sparkline chart={data} />
          <span className="inline-flex items-center gap-1 text-small font-medium text-brand">
            Open <ArrowRight className="size-4 transition-transform group-hover:translate-x-0.5" />
          </span>
        </div>
      </Link>
    </motion.div>
  );
}

export default function Landing() {
  const { data: demo, loading } = useData(() => api.demo(), []);
  return (
    <main>
      <EngineBanner />
      <section className="bg-ink text-white">
        <div className="mx-auto max-w-page px-6 pb-16 pt-6">
          <nav className="flex items-center justify-between">
            <Wordmark inverse />
            <SyntheticBadge className="border-white/25 bg-transparent text-white/75" />
          </nav>
          <div className="mt-14 grid items-center gap-10 lg:grid-cols-12">
            <motion.div
              className="lg:col-span-5"
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.18, ease: "easeOut" }}
            >
              <h1 className="text-[40px] font-semibold leading-[44px] tracking-tight sm:text-[48px] sm:leading-[52px]">
                Measure the diesel you can&apos;t see.
              </h1>
              <p className="mt-5 max-w-md text-[17px] leading-7 text-white/75">
                WattScore calibrates a business&apos;s own generator, flags fuel drift, ranks the cheapest fixes and
                shows how much clean-energy finance the savings can carry.
              </p>
              <a
                href="#pick"
                className="mt-8 inline-flex h-11 items-center gap-2 rounded-md bg-white px-5 font-medium text-ink transition-colors hover:bg-white/90"
              >
                Try the demo <ArrowRight className="size-4" />
              </a>
              <p className="mt-6 text-small text-white/60">
                Finance track · SDG 12, responsible consumption and production
              </p>
            </motion.div>
            <div className="lg:col-span-7">
              <HeroChart />
            </div>
          </div>
        </div>
      </section>

      <section id="pick" className="mx-auto max-w-page px-6 py-14">
        <h2 className="text-h2">Pick a business</h2>
        <p className="mt-1 text-ink-2">Three generator-run businesses in Lagos, twelve weeks of fuel records each.</p>
        <div className="mt-6 grid gap-6 md:grid-cols-3">
          {loading && !demo
            ? [0, 1, 2].map((i) => <Skeleton key={i} className="h-[188px] rounded-card" />)
            : demo?.map((b, i) => <BusinessCard key={b.id} id={b.id} i={i} />)}
        </div>
        <p className="mt-6 text-small text-ink-2">
          All three businesses are synthetic demo data generated for this prototype.
        </p>
      </section>

      <footer className="border-t border-line">
        <div className="mx-auto flex max-w-page flex-col gap-2 px-6 py-6 text-small text-ink-2 sm:flex-row sm:items-center sm:justify-between">
          <span>Team Lagoonfront · Built for the 10Alytics Global Hackathon 2026</span>
          <span className="flex items-center gap-4">
            <Link href="/privacy" className="hover:text-ink">
              Privacy and data
            </Link>
            <a href={REPO} className="inline-flex items-center gap-1.5 hover:text-ink">
              <FolderGit2 className="size-4" /> GitHub
            </a>
          </span>
        </div>
      </footer>
    </main>
  );
}
