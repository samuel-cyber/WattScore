"use client";
import { motion } from "framer-motion";

/** Semicircle gauge: brand arc up to `ratio`, tick at the lender minimum; amber below it. */
export function CoverageGauge({ ratio, min }: { ratio: number | null; min: number }) {
  const max = Math.max(2.5, min * 1.5, (ratio ?? 0) * 1.15);
  const R = 80;
  const cx = 100;
  const cy = 96;
  const pt = (v: number) => {
    const a = Math.PI * (1 - Math.min(Math.max(v, 0), max) / max);
    return [cx + R * Math.cos(a), cy - R * Math.sin(a)] as const;
  };
  const arc = `M ${cx - R} ${cy} A ${R} ${R} 0 0 1 ${cx + R} ${cy}`;
  const frac = ratio != null ? Math.min(ratio, max) / max : 0;
  const below = ratio != null && ratio < min;
  const [tx, ty] = pt(min);
  const [ix, iy] = [cx + (R - 16) * ((tx - cx) / R), cy + (R - 16) * ((ty - cy) / R)];
  const color = below ? "#D97706" : "#0F766E";

  return (
    <figure className="flex flex-col items-center">
      <svg viewBox="0 0 200 116" className="w-full max-w-[260px]" role="img" aria-label={ratio != null ? `Coverage ratio ${ratio.toFixed(2)} against a lender minimum of ${min.toFixed(2)}` : "Enter a quote to see the coverage ratio"}>
        <path d={arc} fill="none" stroke="#F1F1EC" strokeWidth={14} strokeLinecap="round" />
        {ratio != null && (
          <motion.path
            d={arc}
            fill="none"
            stroke={color}
            strokeWidth={14}
            strokeLinecap="round"
            initial={false}
            animate={{ pathLength: Math.max(frac, 0.001) }}
            transition={{ duration: 0.5, ease: "easeOut" }}
          />
        )}
        <line x1={ix} y1={iy} x2={tx + (tx - cx) * 0.12} y2={ty + (ty - cy) * 0.12} stroke="#0B1220" strokeWidth={2.5} strokeLinecap="round" />
        <text x={cx} y={cy - 18} textAnchor="middle" fontSize={30} fontWeight={600} fill="#0B1220" style={{ fontFamily: "var(--font-geist-mono)" }}>
          {ratio != null ? `${ratio.toFixed(2)}×` : "—"}
        </text>
        <text x={cx} y={cy + 2} textAnchor="middle" fontSize={11} fill="#475467">
          coverage at this quote
        </text>
      </svg>
      <figcaption className="mt-1 text-small text-ink-2">
        Lender minimum <span className="figure font-medium text-ink">{min.toFixed(2)}×</span>
        {ratio != null && (
          <span className={below ? " text-flag-ink" : " text-ok"}>{below ? " · below the minimum" : " · clears the minimum"}</span>
        )}
      </figcaption>
    </figure>
  );
}
