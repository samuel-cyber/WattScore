"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useState } from "react";
import { Activity, Receipt, Layers, Landmark, FileCheck, RotateCcw, ChevronDown, Check } from "lucide-react";
import * as Select from "@radix-ui/react-select";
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
  { href: "", label: "Overview", Icon: Activity },
  { href: "/records", label: "Fuel records", Icon: Receipt },
  { href: "/ladder", label: "Fix ladder", Icon: Layers },
  { href: "/financing", label: "Financing", Icon: Landmark },
  { href: "/certificate", label: "Certificate", Icon: FileCheck },
];

function BusinessSwitcher({ id, businesses }: { id: string; businesses: BusinessSummary[] }) {
  const router = useRouter();
  const pathname = usePathname();
  const current = businesses.find((b) => b.id === id);
  return (
    <Select.Root
      value={id}
      onValueChange={(v) => router.push(pathname.replace(`/b/${id}`, `/b/${v}`))}
    >
      <Select.Trigger
        aria-label="Switch business"
        className="flex w-full items-center justify-between gap-2 rounded-md border border-line bg-surface px-3 py-2 text-left text-[14px] shadow-rest hover:bg-surface-2"
      >
        <span className="truncate font-medium">{current?.name ?? "Choose a business"}</span>
        <ChevronDown className="size-4 shrink-0 text-ink-2" />
      </Select.Trigger>
      <Select.Portal>
        <Select.Content position="popper" sideOffset={6} className="z-50 w-[var(--radix-select-trigger-width)] min-w-[240px] rounded-md border border-line bg-surface p-1 shadow-raised">
          <Select.Viewport>
            {businesses.map((b) => (
              <Select.Item
                key={b.id}
                value={b.id}
                className="flex cursor-pointer select-none items-center justify-between gap-2 rounded-[8px] px-2.5 py-2 text-[14px] outline-none data-[highlighted]:bg-surface-2"
              >
                <Select.ItemText>{b.name}</Select.ItemText>
                <span className="flex items-center gap-1.5">
                  <StatusPill state={b.state} />
                  <Select.ItemIndicator>
                    <Check className="size-4 text-brand" />
                  </Select.ItemIndicator>
                </span>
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
      <div className="mx-auto flex min-h-screen max-w-[1440px] flex-col lg:flex-row">
        {/* Sidebar (>=1024) / top tabs (<1024) */}
        <aside className="no-print border-line bg-bg lg:sticky lg:top-0 lg:h-screen lg:w-[248px] lg:shrink-0 lg:border-r">
          <div className="flex h-full flex-col gap-5 p-4 lg:p-5">
            <div className="flex items-center justify-between">
              <Link href="/" aria-label="WattScore home">
                <Wordmark />
              </Link>
              <SyntheticBadge className="lg:hidden" />
            </div>
            <div>
              <p className="label mb-1.5 hidden lg:block">Business</p>
              {demo.data ? <BusinessSwitcher id={id} businesses={demo.data} /> : <Skeleton className="h-10" />}
            </div>
            <nav aria-label="Sections" className="-mx-1 flex gap-1 overflow-x-auto lg:mx-0 lg:flex-col lg:overflow-visible">
              {NAV.map(({ href, label, Icon }) => {
                const to = base + href;
                const active = href === "" ? pathname === base : pathname.startsWith(to);
                return (
                  <Link
                    key={label}
                    href={to}
                    aria-current={active ? "page" : undefined}
                    className={cn(
                      "flex shrink-0 items-center gap-2.5 rounded-md px-3 py-2 text-[14px] font-medium transition-colors",
                      active ? "bg-brand-soft text-brand" : "text-ink-2 hover:bg-surface-2 hover:text-ink",
                    )}
                  >
                    <Icon className="size-4" aria-hidden />
                    {label}
                  </Link>
                );
              })}
            </nav>
            {isDemo && (
              <button
                onClick={reset}
                className="mt-auto hidden items-center gap-2 rounded-md px-3 py-2 text-[13px] text-ink-2 hover:bg-surface-2 hover:text-ink lg:flex"
              >
                <RotateCcw className="size-4" /> Reset demo
              </button>
            )}
          </div>
        </aside>

        <div className="min-w-0 flex-1">
          <header className="no-print flex flex-wrap items-center justify-between gap-3 border-b border-line px-4 py-4 sm:px-8">
            <div className="min-w-0">
              {b ? (
                <>
                  <div className="flex flex-wrap items-center gap-2">
                    <h1 className="text-h3 text-ink sm:text-[20px]">{b.name}</h1>
                    <StatusPill state={b.state} />
                  </div>
                  <p className="text-small text-ink-2">
                    {b.city} · {b.sector} · {b.generator_kva} kVA generator
                  </p>
                </>
              ) : (
                <Skeleton className="h-10 w-64" />
              )}
            </div>
            <div className="flex items-center gap-2">
              {b?.is_synthetic && <SyntheticBadge className="hidden lg:inline-flex" />}
              {chart.data && <RebaselineDialog onDone={() => setVersion((v) => v + 1)} />}
            </div>
          </header>
          <main className="px-4 py-6 sm:px-8 sm:py-8">{children}</main>
        </div>
      </div>
    </BusinessContext.Provider>
  );
}
