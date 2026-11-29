import { AlertTriangle, Landmark, NotebookPen, ReceiptText, PencilLine } from "lucide-react";
import type { Purchase } from "@/lib/types";
import { naira, litres1, shortDate } from "@/lib/format";
import { cn } from "@/lib/utils";

const SOURCE = {
  receipt: { label: "Receipt", Icon: ReceiptText },
  ledger: { label: "Ledger", Icon: NotebookPen },
  bank_alert: { label: "Bank alert", Icon: Landmark },
  manual: { label: "Manual", Icon: PencilLine },
} as const;

export function PurchaseRow({ purchase: p }: { purchase: Purchase }) {
  const s = SOURCE[p.source];
  const hard = p.check.hard_flag;
  const soft = p.check.soft_warning;
  return (
    <li
      className={cn(
        "rounded-[10px] border border-line bg-surface p-3",
        hard && "border-flag/50 bg-flag-soft/50",
      )}
    >
      <div className="flex items-center justify-between gap-3">
        <div className="flex items-center gap-2 text-small">
          <s.Icon className="size-4 text-ink-2" aria-hidden />
          <span className="font-medium text-ink">{shortDate(p.date)}</span>
          <span className="text-ink-2">· {s.label}</span>
        </div>
        <span className="figure text-[14px] font-medium text-ink">{p.amount_paid != null ? naira(p.amount_paid) : "—"}</span>
      </div>
      <div className="mt-1 flex items-center justify-between gap-3 text-small text-ink-2">
        <span className="figure">
          {p.litres != null ? litres1(p.litres) : "—"} @ {p.unit_price != null ? naira(p.unit_price) : "—"}/L
        </span>
        {p.bank_amount != null && <span className="figure">Bank alert {naira(p.bank_amount)}</span>}
      </div>
      {(hard || soft) && p.check.message && (
        <p className={cn("mt-2 flex items-start gap-1.5 text-small", hard ? "text-flag-ink" : "text-ink-2")}>
          {hard ? (
            <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden />
          ) : (
            <span className="mt-[7px] size-2 shrink-0 rounded-full bg-flag" aria-hidden />
          )}
          {p.check.message}
        </p>
      )}
    </li>
  );
}
