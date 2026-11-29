"use client";
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceArea,
  ReferenceDot,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { ControlChart as Chart, Week } from "@/lib/types";
import { lph as fmtLph, litres1, shortDate } from "@/lib/format";
import { WeekStatusPill } from "./badges";

const C = {
  ink: "#15182B",
  ink2: "#4B4E63",
  line: "#D6CBB3",
  brand: "#10163A",
  brandSoft: "#DCDEEA",
  flag: "#F2A516",
  flagInk: "#8A5300",
  flagSoft: "#FBE3A8",
  error: "#A3312A",
  grey: "#8E90A3",
  paper: "#F8F3E8",
};

const MARGIN = { top: 20, right: 28, left: 4, bottom: 0 };
const Y_WIDTH = 48;

type Row = {
  week: number;
  band: [number, number];
  intensity: number | null;
  rolling4: number | null;
  cusum: number | null;
  w: Week;
  visible: boolean;
};

export function useChartGeometry(chart: Chart) {
  const { lph, sigma, h } = chart.baseline;
  const n = chart.weeks.length;
  const flag = chart.flags[0];
  const flaggedWeeks = chart.weeks.filter((w) => w.flagged).map((w) => w.week);
  const lastFlagged = flaggedWeeks.length ? Math.max(...flaggedWeeks) : null;
  const intensities = chart.weeks.map((w) => w.intensity ?? lph);
  const yMin = Math.min(lph - 4 * sigma, ...intensities);
  const yMax = Math.max(lph + 4 * sigma, ...intensities);
  const cusumMax = Math.max(h * 1.3, ...chart.weeks.map((w) => w.cusum));
  return { lph, sigma, h, n, flag, lastFlagged, yMin, yMax, cusumMax };
}

function rows(chart: Chart, visibleWeeks: number): Row[] {
  const { lph, sigma } = chart.baseline;
  const band: [number, number] = [lph - 2 * sigma, lph + 2 * sigma];
  const first = chart.weeks[0];
  const last = chart.weeks[chart.weeks.length - 1];
  // Edge rows carry only the band, so it spans the full x domain (0.5 .. n + 0.5).
  const edge = (week: number, w: Week): Row => ({ week, band, intensity: null, rolling4: null, cusum: null, w, visible: false });
  if (!first) return [];
  return [edge(first.week - 0.5, first), ...chart.weeks.map((w): Row => {
    const visible = w.week <= visibleWeeks;
    return {
      week: w.week,
      band,
      intensity: visible && w.status !== "input_error" ? w.intensity : null,
      rolling4: visible ? w.rolling4 : null,
      cusum: visible ? w.cusum : null,
      w,
      visible,
    };
  }), edge(last.week + 0.5, last)];
}

export function chartSentence(chart: Chart) {
  const f = chart.flags[0];
  const base = fmtLph(chart.baseline.lph);
  if (!f) return `Fuel intensity stayed inside the normal band around ${base} for all ${chart.weeks.length} weeks. No drift was flagged.`;
  const peak = Math.max(...chart.weeks.filter((w) => w.flagged || w.week >= f.start_week).map((w) => w.intensity ?? 0));
  return `Fuel intensity stayed near ${base} until week ${f.start_week}, rose to about ${fmtLph(peak)}, and was flagged in week ${f.detected_week}.`;
}

function WeekTooltip({ active, payload, chart }: { active?: boolean; payload?: { payload: Row }[]; chart: Chart }) {
  if (!active || !payload?.length) return null;
  const r = payload[0].payload;
  if (!r.visible) return null;
  const w = r.w;
  const end = new Date(w.start_date + "T00:00:00");
  end.setDate(end.getDate() + 6);
  const excess = w.intensity !== null ? w.intensity - chart.baseline.lph : null;
  return (
    <div className="w-60 rounded-[3px] border border-ink/70 bg-surface p-3 text-small shadow-raised">
      <div className="flex items-center justify-between gap-2">
        <span className="font-semibold text-ink">Week {w.week}</span>
        <WeekStatusPill status={w.status} flagged={w.flagged} />
      </div>
      <div className="mt-0.5 text-ink-2">
        {shortDate(w.start_date)} – {end.toLocaleDateString("en-GB", { day: "numeric", month: "short" })}
      </div>
      <dl className="mt-2 grid grid-cols-[1fr_auto] gap-x-3 gap-y-0.5">
        <dt className="text-ink-2">Intensity</dt>
        <dd className="figure text-right text-ink">{w.intensity !== null ? fmtLph(w.intensity) : "—"}</dd>
        <dt className="text-ink-2">Fuel / hours</dt>
        <dd className="figure text-right text-ink">
          {litres1(w.litres)} / {w.hours.toFixed(0)} h
        </dd>
        <dt className="text-ink-2">Mean temperature</dt>
        <dd className="figure text-right text-ink">{w.temp_c !== null ? `${w.temp_c.toFixed(1)} °C` : "—"}</dd>
      </dl>
      {w.flagged && excess !== null && (
        <p className="mt-2 border-t border-line pt-2 text-flag-ink">
          <span className="figure font-medium">+{excess.toFixed(2)} L/h</span> above baseline
        </p>
      )}
    </div>
  );
}

type DotProps = { cx?: number; cy?: number; payload?: Row; index?: number };

function makeDot(chart: Chart, upper: number) {
  const detected = chart.flags[0]?.detected_week;
  // eslint-disable-next-line react/display-name
  return (p: DotProps) => {
    const { cx, cy, payload } = p;
    const key = `dot-${payload?.week}`;
    if (cx == null || cy == null || !payload || payload.intensity === null) return <g key={key} />;
    const w = payload.w;
    if (w.week === detected) return <g key={key} />; // drawn by the detection marker
    if (w.flagged)
      return <circle key={key} cx={cx} cy={cy} r={5} fill={C.flag} stroke={C.paper} strokeWidth={2} />;
    const above = (w.intensity ?? 0) > upper;
    return (
      <circle
        key={key}
        cx={cx}
        cy={cy}
        r={4.5}
        fill={above ? C.paper : C.ink}
        stroke={above ? C.flag : C.paper}
        strokeWidth={2}
      />
    );
  };
}

export function ControlChartView({
  chart,
  visibleWeeks,
  mode = "weekly",
  height = 320,
  interactive = true,
  onWeekClick,
}: {
  chart: Chart;
  visibleWeeks: number;
  mode?: "weekly" | "trend";
  height?: number;
  interactive?: boolean;
  onWeekClick?: (week: number) => void;
}) {
  const g = useChartGeometry(chart);
  const data = rows(chart, visibleWeeks);
  const upper = g.lph + 2 * g.sigma;
  const detectedVisible = g.flag && visibleWeeks >= g.flag.detected_week;
  const detectedRow = g.flag ? data.find((r) => r.week === g.flag!.detected_week) : undefined;
  const errorWeeks = chart.weeks.filter((w) => w.status === "input_error" && w.week <= visibleWeeks);
  const missingWeeks = chart.weeks.filter((w) => w.status === "insufficient_data" && w.week <= visibleWeeks);
  const ticks = chart.weeks.map((w) => w.week);

  return (
    <div style={{ height }} className="w-full" role="img" aria-label={chartSentence(chart)}>
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart
          data={data}
          margin={MARGIN}
          onClick={(e: { activeLabel?: string | number } | null) => {
            if (onWeekClick && e?.activeLabel != null) onWeekClick(Number(e.activeLabel));
          }}
        >
          <defs>
            <pattern id="ws-hatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
              <rect width="6" height="6" fill={C.flagSoft} fillOpacity={0.55} />
              <line x1="0" y1="0" x2="0" y2="6" stroke={C.flag} strokeOpacity={0.28} strokeWidth="1.5" />
            </pattern>
          </defs>
          <CartesianGrid vertical={false} stroke={C.line} />
          <XAxis
            dataKey="week"
            type="number"
            domain={[0.5, g.n + 0.5]}
            ticks={ticks}
            tickLine={false}
            axisLine={{ stroke: C.line }}
            tick={{ fill: C.ink2, fontSize: 12 }}
            label={{ value: "Week", position: "insideBottom", offset: 0, fill: C.ink2, fontSize: 12 }}
            height={40}
          />
          <YAxis
            domain={[g.yMin, g.yMax]}
            tickCount={4}
            tickFormatter={(v: number) => v.toFixed(1)}
            tickLine={false}
            axisLine={false}
            width={Y_WIDTH}
            tick={{ fill: C.ink2, fontSize: 12, style: { fontVariantNumeric: "tabular-nums" } }}
            label={{ value: "L/h", angle: 0, position: "top", offset: 8, fill: C.ink2, fontSize: 12 }}
          />
          <Area
            dataKey="band"
            type="linear"
            fill={C.brandSoft}
            fillOpacity={0.7}
            stroke="none"
            isAnimationActive={false}
            activeDot={false}
          />
          {g.flag && g.lastFlagged && detectedVisible && (
            <ReferenceArea
              x1={g.flag.start_week - 0.5}
              x2={Math.min(g.lastFlagged, visibleWeeks) + 0.5}
              fill="url(#ws-hatch)"
              fillOpacity={1}
              stroke={C.flag}
              strokeOpacity={0.6}
              strokeDasharray="3 3"
              ifOverflow="hidden"
              label={{ value: "Drift window", position: "insideBottomLeft", fill: C.flagInk, fontSize: 12, fontWeight: 600 }}
              className="animate-in fade-in-0 duration-300"
            />
          )}
          <ReferenceLine
            y={g.lph}
            stroke={C.brand}
            strokeWidth={1.5}
            strokeDasharray="4 4"
          />
          {mode === "trend" && (
            <Line
              dataKey="rolling4"
              type="monotone"
              stroke={C.ink2}
              strokeWidth={2}
              dot={false}
              activeDot={false}
              connectNulls={false}
              isAnimationActive={false}
            />
          )}
          <Line
            dataKey="intensity"
            type="linear"
            stroke={mode === "trend" ? C.grey : C.ink}
            strokeOpacity={mode === "trend" ? 0.6 : 1}
            strokeWidth={2}
            dot={mode === "weekly" ? makeDot(chart, upper) : false}
            activeDot={interactive ? { r: 6, fill: C.ink, stroke: C.paper, strokeWidth: 2 } : false}
            connectNulls={false}
            isAnimationActive={false}
          />
          {missingWeeks.map((w) => (
            <ReferenceDot key={`m${w.week}`} x={w.week} y={g.lph} r={5} fill={C.paper} stroke={C.grey} strokeDasharray="2 2" />
          ))}
          {errorWeeks.map((w) => (
            <ReferenceDot
              key={`e${w.week}`}
              x={w.week}
              y={Math.min(w.intensity ?? g.lph, g.yMax)}
              r={0}
              shape={(p: { cx?: number; cy?: number }) => (
                <g stroke={C.error} strokeWidth={2.5} strokeLinecap="round">
                  <line x1={(p.cx ?? 0) - 5} y1={(p.cy ?? 0) - 5} x2={(p.cx ?? 0) + 5} y2={(p.cy ?? 0) + 5} />
                  <line x1={(p.cx ?? 0) - 5} y1={(p.cy ?? 0) + 5} x2={(p.cx ?? 0) + 5} y2={(p.cy ?? 0) - 5} />
                </g>
              )}
            />
          ))}
          {g.flag && detectedVisible && detectedRow?.w.intensity != null && (
            <ReferenceDot
              x={g.flag.detected_week}
              y={detectedRow.w.intensity}
              r={0}
              shape={(p: { cx?: number; cy?: number }) => {
                const cx = p.cx ?? 0;
                const cy = p.cy ?? 0;
                // Auditor's circle round the detection point, with a margin note on a short leader.
                const below = cy < 48;
                const ly = below ? cy + 34 : cy - 30;
                return (
                  <g>
                    <circle className="ws-pulse" cx={cx} cy={cy} r={9} fill="none" stroke={C.flag} strokeWidth={1.5} />
                    <circle cx={cx} cy={cy} r={11} fill="none" stroke={C.flag} strokeWidth={1.6} />
                    <circle cx={cx} cy={cy} r={5} fill={C.flag} stroke={C.paper} strokeWidth={2} />
                    <line x1={cx} y1={below ? cy + 11 : cy - 11} x2={cx} y2={below ? ly - 12 : ly + 4} stroke={C.flag} strokeWidth={1} />
                    <text
                      x={cx}
                      y={ly}
                      textAnchor="middle"
                      fill={C.flagInk}
                      fontSize={14}
                      fontStyle="italic"
                      fontWeight={600}
                      style={{ fontFamily: "var(--font-serif)", paintOrder: "stroke", stroke: C.paper, strokeWidth: 4 }}
                    >
                      flagged, week {g.flag!.detected_week}
                    </text>
                  </g>
                );
              }}
            />
          )}
          {interactive && (
            <Tooltip
              content={<WeekTooltip chart={chart} />}
              cursor={{ stroke: C.ink2, strokeWidth: 1, strokeDasharray: "3 3" }}
              isAnimationActive={false}
            />
          )}
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}

export function CusumStrip({ chart, visibleWeeks, height = 96 }: { chart: Chart; visibleWeeks: number; height?: number }) {
  const g = useChartGeometry(chart);
  const data = rows(chart, visibleWeeks);
  const crossing = chart.weeks.find((w) => w.week === g.flag?.detected_week && w.week <= visibleWeeks);
  return (
    <div style={{ height }} className="w-full" aria-hidden>
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart data={data} margin={{ ...MARGIN, top: 8 }}>
          <CartesianGrid vertical={false} stroke={C.line} />
          <XAxis dataKey="week" type="number" domain={[0.5, g.n + 0.5]} hide />
          <YAxis
            domain={[0, g.cusumMax]}
            ticks={[0, g.h]}
            tickLine={false}
            axisLine={false}
            width={Y_WIDTH}
            tick={{ fill: C.ink2, fontSize: 11, style: { fontVariantNumeric: "tabular-nums" } }}
          />
          <Area
            dataKey="cusum"
            type="linear"
            stroke={C.brand}
            strokeWidth={2}
            fill={C.brand}
            fillOpacity={0.15}
            isAnimationActive={false}
            connectNulls={false}
            dot={false}
            activeDot={false}
          />
          <ReferenceLine
            y={g.h}
            stroke={C.flag}
            strokeDasharray="4 4"
            label={{ value: "Alert threshold", position: "insideTopRight", fill: C.flagInk, fontSize: 11 }}
          />
          {crossing && <ReferenceDot x={crossing.week} y={crossing.cusum} r={5} fill={C.flag} stroke="#fff" strokeWidth={2} />}
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}

export function Sparkline({ chart }: { chart: Chart }) {
  const data = chart.weeks.map((w) => ({ week: w.week, intensity: w.intensity, flagged: w.flagged }));
  const vals = chart.weeks.map((w) => w.intensity ?? chart.baseline.lph);
  return (
    <div className="h-9 w-[120px]" aria-hidden>
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart data={data} margin={{ top: 4, right: 4, bottom: 4, left: 4 }}>
          <XAxis dataKey="week" hide />
          <YAxis hide domain={[Math.min(...vals) * 0.98, Math.max(...vals) * 1.02]} />
          <ReferenceLine y={chart.baseline.lph} stroke={C.brand} strokeDasharray="2 2" strokeOpacity={0.6} />
          <Line
            dataKey="intensity"
            stroke={C.ink}
            strokeWidth={1.5}
            isAnimationActive={false}
            dot={(p: { cx?: number; cy?: number; payload?: { flagged: boolean; week: number } }) =>
              p.payload?.flagged && p.cx != null && p.cy != null ? (
                <circle key={p.payload.week} cx={p.cx} cy={p.cy} r={2.5} fill={C.flag} />
              ) : (
                <g key={p.payload?.week} />
              )
            }
          />
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}
