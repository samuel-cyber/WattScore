"use client";
import { Thermometer, Wrench } from "lucide-react";
import { Sheet, SheetContent, SheetTitle, SheetDescription } from "@/components/ui/sheet";
import type { Flag, Purchase } from "@/lib/types";
import { co2, litres1, naira } from "@/lib/format";
import { PurchaseRow } from "./purchase-row";
import { Skeleton } from "./ui/skeleton";

export function EvidenceSheet({
  flag,
  purchases,
  open,
  onOpenChange,
}: {
  flag: Flag | undefined;
  purchases: Purchase[] | undefined;
  open: boolean;
  onOpenChange: (o: boolean) => void;
}) {
  if (!flag) return null;
  const ids = new Set(flag.purchase_ids);
  const evidence = (purchases ?? [])
    .filter((p) => ids.has(p.id))
    .sort((a, b) => Number(b.check.hard_flag) - Number(a.check.hard_flag) || a.date.localeCompare(b.date));
  const lc = flag.load_check;

  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent aria-describedby="evidence-summary">
        <div className="border-b border-line px-6 pb-4 pt-6">
          <SheetTitle className="text-h2">Drift from week {flag.start_week}</SheetTitle>
          <SheetDescription id="evidence-summary" className="mt-1 text-ink-2">
            <span className="num">{naira(flag.naira)}</span> · <span className="num">{litres1(flag.litres)}</span> ·{" "}
            <span className="num">{co2(flag.co2_kg)}</span> above
            this generator&apos;s own baseline. Flagged in week {flag.detected_week}.
          </SheetDescription>
        </div>

        <div className="flex-1 space-y-7 overflow-y-auto px-6 py-6">
          <section>
            <h3 className="label">Checked first: load and heat</h3>
            <div className="mt-3 grid gap-2">
              <div className="flex items-start gap-3 rounded-[10px] bg-surface-2 p-3 text-small">
                <Thermometer className="mt-0.5 size-4 shrink-0 text-ink-2" aria-hidden />
                <p>
                  {lc.temp_anomaly_c != null ? (
                    <>
                      Weather in the drift weeks was{" "}
                      <span className="num">
                        {lc.temp_anomaly_c >= 0 ? "+" : ""}
                        {lc.temp_anomaly_c.toFixed(1)} °C
                      </span>{" "}
                      against the baseline weeks (NASA POWER).
                    </>
                  ) : (
                    "No temperature data for this window."
                  )}
                </p>
              </div>
              <div className="flex items-start gap-3 rounded-[10px] bg-surface-2 p-3 text-small">
                <Wrench className="mt-0.5 size-4 shrink-0 text-ink-2" aria-hidden />
                <p>
                  {lc.equipment_changes.length
                    ? `Equipment logged: ${lc.equipment_changes.join(", ")}.`
                    : "No new equipment was logged in this window."}
                </p>
              </div>
              <p
                className={
                  "rounded-[10px] px-3 py-2 text-small font-medium " +
                  (lc.explained_by_load ? "bg-brand-soft text-brand" : "bg-flag-soft text-flag-ink")
                }
              >
                {lc.explained_by_load ? "Explained by load or heat." : "Not explained by load or heat."}
              </p>
            </div>
          </section>

          <section>
            <h3 className="label">Purchases in this window</h3>
            {!purchases ? (
              <div className="mt-3 space-y-2">
                <Skeleton className="h-16" />
                <Skeleton className="h-16" />
              </div>
            ) : evidence.length ? (
              <ul className="mt-3 space-y-2">
                {evidence.map((p) => (
                  <PurchaseRow key={p.id} purchase={p} />
                ))}
              </ul>
            ) : (
              <p className="mt-3 text-small text-ink-2">No purchases are linked to this window.</p>
            )}
          </section>

          <section>
            <h3 className="label">Possible causes</h3>
            <ol className="mt-3 list-decimal space-y-1.5 pl-5 text-small text-ink">
              {flag.causes.map((c) => (
                <li key={c}>{c}</li>
              ))}
            </ol>
          </section>
        </div>

        <footer className="border-t border-line bg-surface-2 px-6 py-4 text-small text-ink-2">
          WattScore flags patterns, not people. Review the records with the people involved before taking any action.
        </footer>
      </SheetContent>
    </Sheet>
  );
}
