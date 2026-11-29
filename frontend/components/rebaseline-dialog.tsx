"use client";
import { useState } from "react";
import { RefreshCcw } from "lucide-react";
import { toast } from "sonner";
import { Dialog, DialogContent, DialogTitle } from "@/components/ui/sheet";
import { Button } from "@/components/ui/button";
import { api, ApiError, isLive } from "@/lib/api";
import { useBusiness } from "./business-context";

const field = "h-10 w-full rounded-md border border-line bg-surface px-3 text-[14px] figure focus:outline-none focus:ring-2 focus:ring-brand";

export function RebaselineDialog({ onDone }: { onDone: () => void }) {
  const { id, chart } = useBusiness();
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<{ msg: string; field?: string } | null>(null);
  const c = chart?.calibration;
  const [f, setF] = useState({ note: "", hours_start: "", hours_end: "", litres_refilled: "" });

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setErr(null);
    if (!isLive) {
      setErr({ msg: "Re-baselining needs the live engine. The bundled demo is read-only." });
      return;
    }
    setBusy(true);
    try {
      await api.rebaseline(id, {
        note: f.note,
        hours_start: Number(f.hours_start),
        hours_end: Number(f.hours_end),
        litres_refilled: Number(f.litres_refilled),
      });
      toast.success("New baseline set. Drift detection restarts from here.");
      setOpen(false);
      onDone();
    } catch (e) {
      const ae = e as ApiError;
      setErr({ msg: ae.message, field: ae.field });
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <Button variant="secondary" size="sm" onClick={() => setOpen(true)}>
        <RefreshCcw /> Re-baseline
      </Button>
      <DialogContent className="max-w-md p-6">
        <DialogTitle className="text-h3">Re-baseline after a change</DialogTitle>
        <p className="mt-1 text-small text-ink-2">
          After a service, a new load or a fix, run a fresh brim-to-brim calibration. Current baseline:{" "}
          <span className="figure text-ink">{c?.baseline_lph.toFixed(2)} L/h</span>.
        </p>
        <form onSubmit={submit} className="mt-5 grid gap-4">
          <label className="grid gap-1.5 text-small font-medium">
            What changed?
            <input className={field + " font-sans"} required value={f.note} onChange={(e) => setF({ ...f, note: e.target.value })} placeholder="Generator serviced, new injectors" />
          </label>
          <div className="grid grid-cols-2 gap-3">
            <label className="grid gap-1.5 text-small font-medium">
              Hour meter start
              <input className={field} type="number" step="0.1" required value={f.hours_start} onChange={(e) => setF({ ...f, hours_start: e.target.value })} />
            </label>
            <label className="grid gap-1.5 text-small font-medium">
              Hour meter end
              <input className={field} type="number" step="0.1" required value={f.hours_end} onChange={(e) => setF({ ...f, hours_end: e.target.value })} />
            </label>
          </div>
          <label className="grid gap-1.5 text-small font-medium">
            Litres to refill to the brim
            <input className={field} type="number" step="0.1" required value={f.litres_refilled} onChange={(e) => setF({ ...f, litres_refilled: e.target.value })} />
          </label>
          {err && (
            <p role="alert" className="rounded-md bg-flag-soft px-3 py-2 text-small text-flag-ink">
              {err.msg}
            </p>
          )}
          <div className="flex justify-end gap-2">
            <Button type="button" variant="ghost" onClick={() => setOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" disabled={busy}>
              {busy ? "Calibrating…" : "Set new baseline"}
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}
