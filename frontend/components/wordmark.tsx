import { cn } from "@/lib/utils";

export function Wordmark({ inverse, className }: { inverse?: boolean; className?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-2 font-semibold tracking-tight", className)}>
      <svg viewBox="0 0 24 24" className="size-6" aria-hidden>
        <rect width="24" height="24" rx="6" fill="#0F766E" />
        <path d="M5 15.5 9 9l3.5 5L15 11l4 4.5" fill="none" stroke="#fff" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
        <circle cx="15" cy="11" r="1.8" fill="#F59E0B" />
      </svg>
      <span className={cn("text-[17px]", inverse ? "text-white" : "text-ink")}>WattScore</span>
    </span>
  );
}
