import { cn } from "@/lib/utils";
import type { BusinessStateT, ReadinessT } from "@/lib/types";

/** Rubber-stamp status: hairline rectangle, small caps, colour carried by the ink only. */
function Stamp({ tone, children, className }: { tone: "flag" | "ok" | "brand" | "muted" | "error"; children: React.ReactNode; className?: string }) {
  const cls = {
    flag: "border-flag text-flag-ink",
    ok: "border-ok text-ok",
    brand: "border-brand text-brand",
    muted: "border-ink-3 text-ink-2",
    error: "border-error text-error",
  }[tone];
  return <span className={cn("stamp", cls, className)}>{children}</span>;
}

export function SyntheticBadge({ className, inverse }: { className?: string; inverse?: boolean }) {
  return (
    <span
      className={cn(
        "stamp border-dashed",
        inverse ? "border-[#efe7d6]/50 text-[#efe7d6]/80" : "border-ink-3 text-ink-2",
        className,
      )}
    >
      Synthetic demo data
    </span>
  );
}

const STATE: Record<BusinessStateT, { label: string; tone: "flag" | "ok" | "brand" | "muted" }> = {
  drift: { label: "Drift", tone: "flag" },
  clean: { label: "Clean", tone: "ok" },
  oversized: { label: "Oversized", tone: "brand" },
  new: { label: "New", tone: "muted" },
};

export function StatusPill({ state, className }: { state: BusinessStateT; className?: string }) {
  const s = STATE[state];
  return (
    <Stamp tone={s.tone} className={className}>
      {s.label}
    </Stamp>
  );
}

const READY: Record<ReadinessT, { label: string; tone: "flag" | "ok" | "muted" }> = {
  ready: { label: "Ready for financing", tone: "ok" },
  fix_waste_first: { label: "Fix waste first", tone: "flag" },
  not_enough_data: { label: "Not enough data yet", tone: "muted" },
};

export function ReadinessBadge({ readiness, large }: { readiness: ReadinessT; large?: boolean }) {
  const r = READY[readiness];
  return (
    <Stamp tone={r.tone} className={cn(large && "border-2 px-2.5 py-1 text-[13px] tracking-[0.1em]")}>
      {r.label}
    </Stamp>
  );
}

export function WeekStatusPill({ status, flagged }: { status: string; flagged: boolean }) {
  if (status === "input_error") return <Stamp tone="error">Input error</Stamp>;
  if (status === "insufficient_data") return <Stamp tone="muted">Missing hours</Stamp>;
  if (flagged) return <Stamp tone="flag">Flagged</Stamp>;
  return <Stamp tone="ok">Normal</Stamp>;
}

/** Auditor's tickmarks: a drawn tick for a checked week, a circled flag for drift. */
export function Tickmark({ kind, className }: { kind: "tick" | "flag" | "above" | "error" | "missing"; className?: string }) {
  const common = { width: 18, height: 18, viewBox: "0 0 18 18", className: cn("shrink-0", className), "aria-hidden": true } as const;
  if (kind === "tick")
    return (
      <svg {...common}>
        <path d="M3.5 9.5 7 13l7.5-8.5" fill="none" stroke="var(--ok)" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
    );
  if (kind === "above")
    return (
      <svg {...common}>
        <path d="M3.5 9.5 7 13l7.5-8.5" fill="none" stroke="var(--flag)" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
    );
  if (kind === "flag")
    return (
      <svg {...common}>
        <circle cx="9" cy="9" r="7.2" fill="none" stroke="var(--flag)" strokeWidth="1.6" />
        <path d="M9 4.8v5.2" stroke="var(--flag)" strokeWidth="1.8" strokeLinecap="round" />
        <circle cx="9" cy="12.9" r="1.05" fill="var(--flag)" />
      </svg>
    );
  if (kind === "error")
    return (
      <svg {...common}>
        <path d="M5 5l8 8M13 5l-8 8" stroke="var(--error)" strokeWidth="1.8" strokeLinecap="round" />
      </svg>
    );
  return (
    <svg {...common}>
      <circle cx="9" cy="9" r="6" fill="none" stroke="var(--ink-3)" strokeWidth="1.4" strokeDasharray="2 2" />
    </svg>
  );
}
