import { cn } from "@/lib/utils";

/** Wordmark: the name set in the serif beside a boxed auditor's tick. */
export function Wordmark({ inverse, className }: { inverse?: boolean; className?: string }) {
  const ink = inverse ? "#EFE7D6" : "#15182B";
  return (
    <span className={cn("inline-flex items-baseline gap-1.5", className)}>
      <svg viewBox="0 0 20 20" className="size-[18px] translate-y-[3px]" aria-hidden>
        <rect x="1" y="1" width="18" height="18" rx="2" fill="none" stroke={ink} strokeWidth="1.5" />
        <path d="M5 10.5 8.5 14 15 6" fill="none" stroke={inverse ? "#F2A516" : "#F2A516"} strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
      <span className="serif text-[20px] font-semibold tracking-[-0.01em]" style={{ color: ink }}>
        WattScore
      </span>
    </span>
  );
}
