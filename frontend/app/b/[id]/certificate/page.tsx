"use client";
import { Printer } from "lucide-react";
import { api } from "@/lib/api";
import { useData } from "@/lib/use-data";
import { co2, kw, litres1, lph, longDate, months, naira, pct } from "@/lib/format";
import { useBusiness } from "@/components/business-context";
import { ControlChartView } from "@/components/control-chart";
import { ReadinessBadge } from "@/components/badges";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Wordmark } from "@/components/wordmark";

function Section({ n, title, children }: { n: number; title: string; children: React.ReactNode }) {
  return (
    <section className="break-inside-avoid border-t border-line pt-4">
      <h2 className="flex items-baseline gap-2 text-[15px] font-semibold">
        <span className="figure text-ink-2">{n}.</span> {title}
      </h2>
      <div className="mt-2 text-small">{children}</div>
    </section>
  );
}

function KV({ rows }: { rows: [string, React.ReactNode][] }) {
  return (
    <dl className="grid grid-cols-2 gap-x-6 gap-y-1 sm:grid-cols-4">
      {rows.map(([k, v]) => (
        <div key={k}>
          <dt className="text-ink-2">{k}</dt>
          <dd className="font-medium tabular-nums text-ink">{v}</dd>
        </div>
      ))}
    </dl>
  );
}

export default function CertificatePage() {
  const { id, chart, version } = useBusiness();
  const cert = useData(() => api.certificate(id), [id, version]);
  const c = cert.data;

  if (!c || !chart)
    return cert.error ? <div className="card p-6 text-ink-2">{cert.error.message}</div> : <Skeleton className="mx-auto h-[1000px] max-w-[794px] rounded-card" />;

  const b = c.business;
  const f = c.flags[0];
  const fin = c.financing;
  // The certificate chart reuses the overview chart data, rendered statically.
  const certChart = { ...chart, weeks: c.weeks, flags: c.flags };

  return (
    <div>
      <div className="no-print mb-4 flex flex-wrap items-center justify-between gap-3">
        <p className="text-ink-2">A one-page summary a lender or auditor can keep. Save it as a PDF from the print dialog.</p>
        <Button onClick={() => window.print()}>
          <Printer /> Save as PDF
        </Button>
      </div>

      <article className="print-page relative mx-auto max-w-[794px] overflow-hidden rounded-card border border-line bg-white p-8 shadow-rest sm:p-10">
        {b.is_synthetic && (
          <div aria-hidden className="pointer-events-none absolute inset-0 flex items-center justify-center">
            <span className="-rotate-[30deg] select-none whitespace-nowrap text-[96px] font-bold tracking-widest text-ink opacity-[0.06]">
              SYNTHETIC DEMO
            </span>
          </div>
        )}
        <header className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <Wordmark />
            <h1 className="mt-3 text-h2">Diesel Baseline Certificate</h1>
          </div>
          <div className="text-right text-small text-ink-2">
            <p className="figure text-ink">{c.certificate_id}</p>
            <p>{longDate(c.generated_at)}</p>
          </div>
        </header>

        <div className="mt-6 space-y-5">
          <Section n={1} title="Business and generator">
            <KV
              rows={[
                ["Business", b.name],
                ["Location", b.city],
                ["Sector", b.sector],
                ["Generator", `${c.generator.kva} kVA ${c.generator.fuel_type}`],
                ["Rated output", kw(c.generator.rated_kw)],
                ["Full-load burn", lph(c.generator.full_load_lph)],
                ["No-load burn", lph(c.generator.no_load_lph)],
                ["Fuel curve", `F0 ${c.generator.f0} · F1 ${c.generator.f1}`],
              ]}
            />
          </Section>

          <Section n={2} title="Calibration">
            <KV
              rows={[
                ["Run", `${(c.calibration.hours_end - c.calibration.hours_start).toFixed(1)} h`],
                ["Refilled", litres1(c.calibration.litres_refilled)],
                ["Baseline", lph(c.calibration.baseline_lph)],
                ["Implied load", `${pct(c.calibration.implied_load_pct)} · ${kw(c.calibration.implied_load_kw)}`],
              ]}
            />
            <p className="mt-2 text-ink-2">{c.calibration.message}</p>
          </Section>

          <Section n={3} title={`${c.weeks.length}-week fuel intensity`}>
            <div className="-mx-2">
              <ControlChartView chart={certChart} visibleWeeks={99} height={230} interactive={false} />
            </div>
          </Section>

          <Section n={4} title="Flags and the load check">
            {f ? (
              <>
                <p>
                  Drift from week {f.start_week}, flagged in week {f.detected_week}:{" "}
                  <span className="figure font-medium">{naira(f.naira)}</span> · <span className="figure">{litres1(f.litres)}</span> ·{" "}
                  <span className="figure">{co2(f.co2_kg)}</span> above the calibrated baseline.
                </p>
                <p className="mt-1 text-ink-2">
                  Load check: {f.load_check.explained_by_load ? "explained by load or heat" : "not explained by load or heat"}
                  {f.load_check.temp_anomaly_c != null && ` (temperature ${f.load_check.temp_anomaly_c >= 0 ? "+" : ""}${f.load_check.temp_anomaly_c.toFixed(1)} °C vs baseline weeks)`}.
                </p>
              </>
            ) : (
              <p>No drift flagged. Every week sits within the normal band for this generator.</p>
            )}
          </Section>

          <Section n={5} title="Fix ladder">
            <table className="w-full">
              <thead className="text-ink-2">
                <tr>
                  <th className="py-1 text-left font-normal">Fix</th>
                  <th className="py-1 text-right font-normal">Upfront</th>
                  <th className="py-1 text-right font-normal">Saving / month</th>
                  <th className="py-1 text-right font-normal">Payback</th>
                </tr>
              </thead>
              <tbody className="figure">
                {c.ladder.map((r) => (
                  <tr key={r.key} className="border-t border-line">
                    <td className="py-1 font-sans">
                      {r.rank}. {r.name}
                      {r.is_illustrative_cost && <span className="text-ink-2"> (illustrative cost)</span>}
                    </td>
                    <td className="py-1 text-right">{r.capex_naira != null ? naira(r.capex_naira) : "Quote needed"}</td>
                    <td className="py-1 text-right">{r.naira_per_month != null ? naira(r.naira_per_month) : "—"}</td>
                    <td className="py-1 text-right">{r.payback_months != null ? months(r.payback_months) : r.capex_naira === 0 && (r.naira_per_month ?? 0) > 0 ? "Immediate" : "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Section>

          <Section n={6} title="Financing readiness">
            <div className="mb-2">
              <ReadinessBadge readiness={fin.readiness} />
            </div>
            <KV
              rows={[
                ["Verified spend / month", naira(fin.verified_monthly_spend)],
                ["Projected saving / month", naira(fin.projected_monthly_saving)],
                ["Max payment / month", naira(fin.max_affordable_payment)],
                ["Max principal", naira(fin.max_principal)],
              ]}
            />
            <p className="mt-2 text-ink-2">
              Illustrative lender terms: {fin.min_coverage_ratio}× minimum coverage, {fin.annual_rate_pct}% a year, {fin.tenor_months} months.
            </p>
          </Section>

          <Section n={7} title="Method notes">
            <ul className="list-disc space-y-0.5 pl-5 text-ink-2">
              {c.method_notes.map((m) => (
                <li key={m}>{m}</li>
              ))}
            </ul>
          </Section>

          <Section n={8} title="Limitations">
            <p className="text-ink-2">Estimates, not measurements, except where stated. Not a credit decision.</p>
          </Section>
        </div>
      </article>
    </div>
  );
}
