import { AlertTriangle, CheckCircle2, Gauge, CircleDashed, FlaskConical, Clock3 } from "lucide-react";
import { cn } from "@/lib/utils";
import type { BusinessStateT, ReadinessT } from "@/lib/types";

const pill = "inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[12px] font-medium leading-5 whitespace-nowrap";

export function SyntheticBadge({ className }: { className?: string }) {
  return (
    <span className={cn(pill, "border border-ink-2/30 text-ink-2 bg-surface", className)}>
      <FlaskConical className="size-3.5" aria-hidden />
      Synthetic demo data
    </span>
  );
}

const STATE: Record<BusinessStateT, { label: string; cls: string; Icon: typeof AlertTriangle }> = {
  drift: { label: "Drift", cls: "bg-flag-soft text-flag-ink", Icon: AlertTriangle },
  clean: { label: "Clean", cls: "bg-ok-soft text-ok", Icon: CheckCircle2 },
  oversized: { label: "Oversized", cls: "bg-brand-soft text-brand", Icon: Gauge },
  new: { label: "New", cls: "bg-surface-2 text-ink-2", Icon: CircleDashed },
};

export function StatusPill({ state, className }: { state: BusinessStateT; className?: string }) {
  const s = STATE[state];
  return (
    <span className={cn(pill, s.cls, className)}>
      <s.Icon className="size-3.5" aria-hidden />
      {s.label}
    </span>
  );
}

const READY: Record<ReadinessT, { label: string; cls: string; Icon: typeof AlertTriangle }> = {
  ready: { label: "Ready for financing", cls: "bg-ok-soft text-ok", Icon: CheckCircle2 },
  fix_waste_first: { label: "Fix waste first", cls: "bg-flag-soft text-flag-ink", Icon: AlertTriangle },
  not_enough_data: { label: "Not enough data yet", cls: "bg-surface-2 text-ink-2", Icon: Clock3 },
};

export function ReadinessBadge({ readiness, large }: { readiness: ReadinessT; large?: boolean }) {
  const r = READY[readiness];
  return (
    <span className={cn(pill, r.cls, large && "px-4 py-1.5 text-[15px] leading-6 [&_svg]:size-5")}>
      <r.Icon aria-hidden />
      {r.label}
    </span>
  );
}

export function WeekStatusPill({ status, flagged }: { status: string; flagged: boolean }) {
  if (status === "input_error") return <span className={cn(pill, "bg-error-soft text-error")}>Input error</span>;
  if (status === "insufficient_data") return <span className={cn(pill, "bg-surface-2 text-ink-2")}>Missing hours</span>;
  if (flagged) return <span className={cn(pill, "bg-flag-soft text-flag-ink")}>Flagged</span>;
  return <span className={cn(pill, "bg-ok-soft text-ok")}>Normal</span>;
}
