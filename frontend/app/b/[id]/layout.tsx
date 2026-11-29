"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useState } from "react";
import { ChevronDown, Check, RotateCcw } from "lucide-react";
import * as Select from "@radix-ui/react-select";
import { motion } from "framer-motion";
import { toast } from "sonner";
import { api, isLive } from "@/lib/api";
import { useData } from "@/lib/use-data";
import { cn } from "@/lib/utils";
import { BusinessContext } from "@/components/business-context";
import { StatusPill, SyntheticBadge } from "@/components/badges";
import { Wordmark } from "@/components/wordmark";
import { EngineBanner } from "@/components/engine-banner";
import { Skeleton } from "@/components/ui/skeleton";
import { RebaselineDialog } from "@/components/rebaseline-dialog";
import type { BusinessSummary } from "@/lib/types";

const NAV = [
  { href: "", label: "Overview" },
  { href: "/records", label: "Fuel records" },
  { href: "/ladder", label: "Fix ladder" },
  { href: "/financing", label: "Financing" },
  { href: "/certificate", label: "Certificate" },
];

function BusinessSwitcher({ id, businesses }: { id: string; businesses: BusinessSummary[] }) {
  const router = useRouter();
  const pathname = usePathname();
  const current = businesses.find((b) => b.id === id);
  return (
    <Select.Root value={id} onValueChange={(v) => router.push(pathname.replace(`/b/${id}`, `/b/${v}`))}>
      <Select.Trigger
        aria-label="Switch business"
        className="flex h-9 min-w-0 items-center gap-2 rounded-[3px] border border-[#efe7d6]/25 px-3 text-left text-[14px] text-[#efe7d6] transition-colors hover:border-[#efe7d6]/50 hover:bg-white/5"
      >
        <span className="truncate">{current?.name ?? "Choose a business"}</span>
        <ChevronDown className="size-4 shrink-0 opacity-70" />
      </Select.Trigger>
      <Select.Portal>
        <Select.Content
          position="popper"
          sideOffset={6}
          className="z-50 min-w-[280px] rounded-[3px] border border-line bg-surface p-1 shadow-raised"
        >
          <Select.Viewport>
            {businesses.map((b) => (
              <Select.Item
                key={b.id}
                value={b.id}
                className="flex cursor-pointer select-none items-center justify-between gap-3 rounded-[2px] px-2.5 py-2 text-[14px] outline-none data-[highlighted]:bg-surface-2"
              >
                <span className="flex items-center gap-2">
                  <Select.ItemIndicator className="w-4">
                    <Check className="size-4 text-brand" />
                  </Select.ItemIndicator>
                  <Select.ItemText>{b.name}</Select.ItemText>
                </span>
                <StatusPill state={b.state} />
              </Select.Item>
            ))}
          </Select.Viewport>
        </Select.Content>
      </Select.Portal>
    </Select.Root>
  );
}

export default function BusinessLayout({ children, params }: { children: React.ReactNode; params: { id: string } }) {
  const id = params.id;
  const pathname = usePathname();
  const base = `/b/${id}`;
  const [version, setVersion] = useState(0);
  const demo = useData(() => api.demo(), []);
  const chart = useData(() => api.chart(id), [id, version]);
  const b = chart.data?.business ?? demo.data?.find((d) => d.id === id);
  const isDemo = ["supermarket", "print_press", "cold_room"].includes(id);

  async function reset() {
    try {
      if (!isLive) {
        toast("Demo restored", { description: "The bundled demo data is read-only, so nothing changed." });
        return;
      }
      await api.reset(id);
      setVersion((v) => v + 1);
      toast.success("Demo restored to its seed data");
    } catch (e) {
      toast.error((e as Error).message);
    }
  }

  const ctx = {
    id,
    chart: chart.data,
    chartError: chart.error,
    demo: demo.data,
    reloadChart: chart.reload,
    version,
    bump: () => setVersion((v) => v + 1),
  };

  return (
    <BusinessContext.Provider value={ctx}>
      <EngineBanner />
      <header className="no-print bg-brand text-[#efe7d6]">
        <div className="mx-auto flex max-w-page flex-wrap items-center justify-between gap-x-6 gap-y-3 px-4 pt-3 sm:px-8">
          <div className="flex min-w-0 items-center gap-5">
            <Link href="/" aria-label="WattScore home" className="shrink-0">
              <Wordmark inverse />
            </Link>
            {demo.data ? <BusinessSwitcher id={id} businesses={demo.data} /> : <Skeleton className="h-9 w-48 bg-white/10" />}
          </div>
          {b?.is_synthetic && <SyntheticBadge inverse />}
        </div>
        <nav aria-label="Sections" className="mx-auto mt-3 max-w-page overflow-x-auto px-4 sm:px-8">
          <ul className="flex gap-1">
            {NAV.map(({ href, label }) => {
              const to = base + href;
              const active = href === "" ? pathname === base : pathname.startsWith(to);
              return (
                <li key={label}>
                  <Link
                    href={to}
                    aria-current={active ? "page" : undefined}
                    className={cn(
                      "relative block whitespace-nowrap rounded-t-[3px] px-3.5 pb-2.5 pt-2 text-[14px] font-medium transition-colors",
                      active ? "text-ink" : "text-[#efe7d6]/75 hover:bg-white/5 hover:text-[#efe7d6]",
                    )}
                  >
                    {active && (
                      <motion.span
                        layoutId="tab-active"
                        className="absolute inset-0 rounded-t-[3px] border-t-[3px] border-flag bg-bg"
                        transition={{ type: "spring", stiffness: 420, damping: 36 }}
                        aria-hidden
                      />
                    )}
                    <span className="relative">{label}</span>
                  </Link>
                </li>
              );
            })}
          </ul>
        </nav>
      </header>

      <div className="mx-auto max-w-page px-4 sm:px-8">
        <div className="no-print flex flex-wrap items-end justify-between gap-4 border-b border-ink/80 pb-4 pt-7">
          <div className="min-w-0">
            {b ? (
              <>
                <div className="flex flex-wrap items-center gap-3">
                  <h1 className="serif text-[30px] font-semibold leading-9 tracking-[-0.01em] text-ink">{b.name}</h1>
                  <StatusPill state={b.state} />
                </div>
                <p className="mt-1 text-small text-ink-2">
                  {b.city} · {b.sector} · {b.generator_kva} kVA diesel generator
                </p>
              </>
            ) : (
              <Skeleton className="h-14 w-72" />
            )}
          </div>
          <div className="flex items-center gap-2">
            {isDemo && (
              <button
                onClick={reset}
                className="inline-flex h-8 items-center gap-1.5 rounded-[3px] px-2.5 text-[13px] text-ink-2 hover:bg-surface-2 hover:text-ink"
              >
                <RotateCcw className="size-3.5" /> Reset demo
              </button>
            )}
            {chart.data && <RebaselineDialog onDone={() => setVersion((v) => v + 1)} />}
          </div>
        </div>
        <main className="py-8">{children}</main>
      </div>
    </BusinessContext.Provider>
  );
}
