"use client";
import { useCallback, useRef, useState } from "react";
import { AlertTriangle, FileUp, Loader2 } from "lucide-react";
import { toast } from "sonner";
import { api, ApiError, isLive } from "@/lib/api";
import { useData } from "@/lib/use-data";
import { naira, litres1, shortDate } from "@/lib/format";
import { cn } from "@/lib/utils";
import { useBusiness } from "@/components/business-context";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogTitle } from "@/components/ui/sheet";
import { Skeleton } from "@/components/ui/skeleton";
import type { Purchase } from "@/lib/types";

const SOURCE_LABEL = { receipt: "Receipt", ledger: "Ledger", bank_alert: "Bank alert", manual: "Manual" } as const;
const ACCEPT = ["image/jpeg", "image/png", "application/pdf"];

function blankDraft(): Purchase {
  return {
    id: `manual-${Date.now()}`,
    date: new Date().toISOString().slice(0, 10),
    litres: null,
    unit_price: null,
    amount_paid: null,
    bank_amount: null,
    source: "manual",
    confidence: null,
    confirmed: false,
    check: { hard_flag: false, hard_gap_pct: null, soft_warning: false, price_vs_median_pct: null, message: null },
    image_url: null,
  };
}

function UploadDrop({ onDrafts }: { onDrafts: (d: Purchase[], failed?: string) => void }) {
  const [consent, setConsent] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [over, setOver] = useState(false);
  const input = useRef<HTMLInputElement>(null);

  const handle = useCallback(
    async (file: File | undefined) => {
      if (!file || !consent) return;
      if (!ACCEPT.includes(file.type)) return toast.error("Use a JPG, PNG or PDF file.");
      if (file.size > 8 * 1024 * 1024) return toast.error("Files must be 8 MB or smaller.");
      setBusy(file.name);
      try {
        const r = await api.extract(file, consent);
        onDrafts(r.drafts);
      } catch (e) {
        onDrafts([blankDraft()], (e as ApiError).message);
      } finally {
        setBusy(null);
      }
    },
    [consent, onDrafts],
  );

  return (
    <section className="card p-6" aria-labelledby="upload-title">
      <h2 id="upload-title" className="text-h3">
        Add fuel records
      </h2>
      <label className="mt-3 flex items-start gap-3 rounded-[3px] bg-surface-2 p-3 text-small">
        <input type="checkbox" className="mt-0.5 size-4 accent-[#10163A]" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
        <span>
          I have the right to share these records. Images are sent to an AI service outside Nigeria to be read and
          aren&apos;t stored afterwards.
        </span>
      </label>
      <div
        role="button"
        tabIndex={consent ? 0 : -1}
        aria-disabled={!consent}
        onClick={() => consent && input.current?.click()}
        onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && consent && input.current?.click()}
        onDragOver={(e) => {
          e.preventDefault();
          if (consent) setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => {
          e.preventDefault();
          setOver(false);
          handle(e.dataTransfer.files[0]);
        }}
        className={cn(
          "mt-4 flex min-h-[150px] flex-col items-center justify-center gap-2 rounded-card border-2 border-dashed p-6 text-center transition-colors",
          !consent && "cursor-not-allowed border-line opacity-60",
          consent && "cursor-pointer border-brand/40 hover:bg-brand-soft/30",
          over && "border-brand bg-brand-soft/40",
        )}
      >
        {busy ? (
          <>
            <Loader2 className="size-6 animate-spin text-brand" aria-hidden />
            <p className="font-medium">Reading…</p>
            <p className="text-small text-ink-2">{busy}</p>
          </>
        ) : (
          <>
            <FileUp className="size-6 text-brand" aria-hidden />
            <p className="font-medium">Drop receipts, ledger photos or bank alerts</p>
            <p className="text-small text-ink-2">JPG, PNG or PDF, up to 8 MB{consent ? "" : " · tick the box above first"}</p>
          </>
        )}
        <input
          ref={input}
          type="file"
          accept=".jpg,.jpeg,.png,.pdf"
          className="hidden"
          onChange={(e) => {
            handle(e.target.files?.[0]);
            e.target.value = ""; // so picking the same file again still uploads
          }}
        />
      </div>
      {!isLive && <p className="mt-2 text-small text-ink-2">Offline demo: any file returns a cached sample receipt.</p>}
    </section>
  );
}

function ConfirmTable({
  drafts,
  failed,
  onClose,
  onConfirm,
}: {
  drafts: Purchase[];
  failed?: string;
  onClose: () => void;
  onConfirm: (d: Purchase[]) => Promise<void>;
}) {
  const [rows, setRows] = useState(drafts);
  const [busy, setBusy] = useState(false);
  const set = (i: number, k: keyof Purchase, v: string) =>
    setRows((r) => r.map((row, j) => (j === i ? { ...row, [k]: k === "date" || k === "source" ? v : v === "" ? null : Number(v) } : row)));
  const low = (p: Purchase) => p.confidence != null && p.confidence < 0.7;
  const cell = (warn: boolean) =>
    cn("figure h-9 w-full min-w-[90px] rounded-md border bg-surface px-2 text-[13px] focus:outline-none focus:ring-2 focus:ring-brand", warn ? "border-flag ring-1 ring-flag" : "border-line");

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-4xl p-6">
        <DialogTitle className="text-h3">Check what we read</DialogTitle>
        {failed ? (
          <p className="mt-1 text-small text-flag-ink">{failed}</p>
        ) : (
          <p className="mt-1 text-small text-ink-2">Every cell is editable. Amber cells were hard to read: check this value.</p>
        )}
        <div className="mt-4 overflow-x-auto">
          <table className="w-full text-left text-small">
            <thead>
              <tr className="label">
                <th className="pb-2 pr-2">Date</th>
                <th className="pb-2 pr-2">Source</th>
                <th className="pb-2 pr-2">Litres</th>
                <th className="pb-2 pr-2">₦ / L</th>
                <th className="pb-2 pr-2">Amount</th>
                <th className="pb-2 pr-2">Bank alert</th>
                <th className="pb-2">Confidence</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((p, i) => [
                <tr key={p.id}>
                  <td className="py-1 pr-2">
                    <input type="date" className={cell(false)} value={p.date} onChange={(e) => set(i, "date", e.target.value)} />
                  </td>
                  <td className="py-1 pr-2">
                    <select className={cell(false)} value={p.source} onChange={(e) => set(i, "source", e.target.value)}>
                      {Object.entries(SOURCE_LABEL).map(([k, v]) => (
                        <option key={k} value={k}>
                          {v}
                        </option>
                      ))}
                    </select>
                  </td>
                  {(["litres", "unit_price", "amount_paid", "bank_amount"] as const).map((k) => (
                    <td key={k} className="py-1 pr-2">
                      <input
                        type="number"
                        title={low(p) ? "Check this value" : undefined}
                        className={cell(low(p))}
                        value={p[k] ?? ""}
                        onChange={(e) => set(i, k, e.target.value)}
                      />
                    </td>
                  ))}
                  <td className="figure py-1 text-ink-2">{p.confidence != null ? `${Math.round(p.confidence * 100)}%` : "—"}</td>
                </tr>,
                p.check.message && (
                  <tr key={`${p.id}-note`}>
                    <td colSpan={7} className="pb-2 text-[12px] text-flag-ink">
                      {p.check.message}
                    </td>
                  </tr>
                ),
              ])}
            </tbody>
          </table>
        </div>
        <div className="mt-5 flex justify-end gap-2">
          <Button variant="ghost" onClick={onClose}>
            Discard
          </Button>
          <Button
            disabled={busy}
            onClick={async () => {
              setBusy(true);
              try {
                await onConfirm(rows);
              } finally {
                setBusy(false);
              }
            }}
          >
            {busy ? "Adding…" : "Confirm and add"}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}

export default function RecordsPage() {
  const { id, version, bump } = useBusiness();
  const purchases = useData(() => api.purchases(id), [id, version]);
  const [local, setLocal] = useState<Purchase[]>([]);
  const [drafts, setDrafts] = useState<{ rows: Purchase[]; failed?: string } | null>(null);
  const all = [...local, ...(purchases.data ?? [])].sort((a, b) => b.date.localeCompare(a.date));

  return (
    <div className="grid gap-6">
      <div>
        <h1 className="text-h1">Fuel records</h1>
        <p className="mt-1 text-ink-2">Every delivery, checked against the bank alert and this business&apos;s own recent prices.</p>
      </div>
      <UploadDrop onDrafts={useCallback((rows: Purchase[], failed?: string) => setDrafts({ rows, failed }), [])} />

      <section className="card overflow-hidden" aria-labelledby="table-title">
        <div className="flex items-center justify-between px-6 pb-3 pt-5">
          <h2 id="table-title" className="text-h3">
            All purchases
          </h2>
          <span className="text-small text-ink-2">{all.length} records · newest first</span>
        </div>
        {!purchases.data ? (
          <div className="space-y-2 px-6 pb-6">
            {[0, 1, 2, 3].map((i) => (
              <Skeleton key={i} className="h-10" />
            ))}
          </div>
        ) : all.length === 0 ? (
          <p className="px-6 pb-6 text-ink-2">Add at least 4 weeks of purchases and hours to start drift detection.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[720px] text-left text-small">
              <thead className="bg-surface-2">
                <tr className="label">
                  <th className="px-6 py-2.5">Date</th>
                  <th className="px-3 py-2.5">Source</th>
                  <th className="px-3 py-2.5 text-right">Litres</th>
                  <th className="px-3 py-2.5 text-right">₦ / L</th>
                  <th className="px-3 py-2.5 text-right">Amount</th>
                  <th className="px-3 py-2.5 text-right">Bank alert</th>
                  <th className="px-6 py-2.5">Check</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {all.map((p) => (
                  <tr key={p.id} className={cn(p.check.hard_flag && "bg-flag-soft/60")}>
                    <td className="whitespace-nowrap px-6 py-2.5 font-medium">{shortDate(p.date)}</td>
                    <td className="px-3 py-2.5 text-ink-2">{SOURCE_LABEL[p.source]}</td>
                    <td className="figure px-3 py-2.5 text-right">{p.litres != null ? litres1(p.litres) : "—"}</td>
                    <td className="figure px-3 py-2.5 text-right">{p.unit_price != null ? naira(p.unit_price) : "—"}</td>
                    <td className="figure px-3 py-2.5 text-right">{p.amount_paid != null ? naira(p.amount_paid) : "—"}</td>
                    <td className="figure px-3 py-2.5 text-right">{p.bank_amount != null ? naira(p.bank_amount) : "—"}</td>
                    <td className="px-6 py-2.5">
                      {p.check.hard_flag ? (
                        <span className="flex items-start gap-1.5 text-flag-ink">
                          <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden />
                          {p.check.message}
                        </span>
                      ) : p.check.soft_warning ? (
                        <span className="flex items-start gap-1.5 text-ink-2">
                          <span className="mt-[7px] size-2 shrink-0 rounded-full bg-flag" aria-hidden />
                          {p.check.message}
                        </span>
                      ) : (
                        <span className="text-ok">OK</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {drafts && (
        <ConfirmTable
          drafts={drafts.rows}
          failed={drafts.failed}
          onClose={() => setDrafts(null)}
          onConfirm={async (rows) => {
            try {
              const added = await api.addPurchases(id, rows);
              if (isLive) bump();
              else setLocal((l) => [...added, ...l]);
              toast.success(`${rows.length} record${rows.length > 1 ? "s" : ""} added`);
              setDrafts(null);
            } catch (e) {
              toast.error((e as ApiError).message);
            }
          }}
        />
      )}
    </div>
  );
}
