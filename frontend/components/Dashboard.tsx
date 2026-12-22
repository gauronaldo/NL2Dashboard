"use client";

import { useState } from "react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ComposedChart,
  Funnel,
  FunnelChart,
  LabelList,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  PolarAngleAxis,
  PolarGrid,
  PolarRadiusAxis,
  Radar,
  RadarChart,
  ReferenceLine,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  Treemap,
  XAxis,
  YAxis,
  ZAxis,
} from "recharts";
import { AnimatedIcon } from "@/components/AnimatedIcon";
import { sanitizeFilename } from "@/lib/csv";
import type { Catalog, ChartKind, DashboardWidget, FilterKind, Output, Series } from "@/lib/types";

/** Page-level filter wiring: clicking a chart applies a real (server-side) filter instead of a visual highlight. */
export type DashboardFilter = {
  selection: Record<FilterKind, string | null>;
  options: Record<FilterKind, string[]>;
  onSelect: (kind: FilterKind, label: string) => void;
};

const CHART_COLORS = ["#2986ff", "#38bdf8", "#22c55e", "#818cf8", "#06b6d4", "#64748b"];

const CHART_LABELS: Record<ChartKind, string> = {
  bar: "Cột dọc",
  horizontal_bar: "Cột ngang",
  line: "Đường",
  area: "Vùng",
  composed: "Kết hợp (Cột + TB)",
  pie: "Tròn (Pie)",
  donut: "Vành khuyên (Donut)",
  scatter: "Phân tán (Scatter)",
  radar: "Mạng nhện (Radar)",
  treemap: "Bản đồ khối (Treemap)",
  funnel: "Phễu (Funnel)",
  kpi_card: "Thẻ chỉ số",
  table: "Bảng dữ liệu",
};

const SWITCHABLE_CHARTS: ChartKind[] = [
  "bar",
  "horizontal_bar",
  "line",
  "area",
  "composed",
  "pie",
  "donut",
  "scatter",
  "radar",
  "treemap",
  "funnel",
  "kpi_card",
  "table",
];

const QUICK_SWITCH_CHARTS: { kind: ChartKind; shortLabel: string }[] = [
  { kind: "area", shortLabel: "Vùng" },
  { kind: "bar", shortLabel: "Cột" },
  { kind: "line", shortLabel: "Đường" },
];

type PeriodRow = {
  index: number;
  label: string;
  value: number;
  diff: number | null;
  pct: number | null;
  vsAvgPct: number | null;
};

type SeriesStats = {
  avg: number;
  min: number;
  max: number;
  spread: number;
  sum: number;
  peakPoint: { label: string; value: number } | null;
  troughPoint: { label: string; value: number } | null;
  periodDeltas: PeriodRow[];
};

function computeSeriesStats(points: Series): SeriesStats {
  if (!points.length) {
    return { avg: 0, min: 0, max: 0, spread: 0, sum: 0, peakPoint: null, troughPoint: null, periodDeltas: [] };
  }
  const values = points.map(p => Number(p.value || 0));
  const rawSum = values.reduce((acc, v) => acc + v, 0);
  const sum = values.reduce((acc, v) => acc + Math.max(0, v), 0);
  const avg = rawSum / points.length;
  let minIdx = 0;
  let maxIdx = 0;
  for (let i = 1; i < points.length; i++) {
    if (values[i] < values[minIdx]) minIdx = i;
    if (values[i] > values[maxIdx]) maxIdx = i;
  }
  const min = values[minIdx];
  const max = values[maxIdx];
  const periodDeltas: PeriodRow[] = points.map((p, idx) => {
    const val = values[idx];
    const prev = idx > 0 ? values[idx - 1] : null;
    const diff = prev !== null ? val - prev : null;
    const pct = diff !== null && prev !== null && prev !== 0 ? (diff / Math.abs(prev)) * 100 : null;
    const vsAvgPct = avg !== 0 ? ((val - avg) / Math.abs(avg)) * 100 : null;
    return { index: idx + 1, label: p.label, value: val, diff, pct, vsAvgPct };
  });
  return {
    avg,
    min,
    max,
    spread: max - min,
    sum,
    peakPoint: { label: points[maxIdx].label, value: max },
    troughPoint: { label: points[minIdx].label, value: min },
    periodDeltas,
  };
}

function sameSeriesData(a?: Series, b?: Series): boolean {
  if (!a?.length || !b?.length) return false;
  if (a.length !== b.length) return false;
  return (
    a[0].label === b[0].label
    && a[0].value === b[0].value
    && a[a.length - 1].label === b[b.length - 1].label
    && a[a.length - 1].value === b[b.length - 1].value
  );
}

function MiniSparkline({ points }: { points: Series }) {
  if (points.length < 2) return null;
  const values = points.map(p => Number(p.value || 0));
  const min = Math.min(...values);
  const max = Math.max(...values);
  const span = max - min || 1;
  const coords = values.map((val, idx) => {
    const x = 2 + (idx / (values.length - 1)) * 84;
    const y = 23 - ((val - min) / span) * 18;
    return `${x.toFixed(1)},${y.toFixed(1)}`;
  });
  const linePoints = coords.join(" ");
  const areaPoints = `2,26 ${linePoints} 86,26`;
  return (
    <svg width="88" height="28" viewBox="0 0 88 28" className="kpi-sparkline" aria-hidden="true">
      <polygon points={areaPoints} fill="var(--chart-area-fill)" />
      <polyline
        fill="none"
        stroke="var(--chart-bar)"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
        points={linePoints}
      />
    </svg>
  );
}

function DeltaBadge({ delta }: { delta?: NonNullable<Output["result"]>["analytics"] extends infer A ? A extends { delta?: infer D } ? D : never : never }) {
  if (!delta || delta.pct === null || delta.pct === undefined) return null;
  const up = delta.diff > 0;
  const down = delta.diff < 0;
  const sign = up ? "+" : "";
  return (
    <span
      className={`delta-badge ${up ? "up" : down ? "down" : "flat"}`}
      title={`${delta.from_label} → ${delta.to_label}: ${sign}${formatVi(delta.diff)}`}
    >
      {up ? "▲" : down ? "▼" : "•"} {sign}{formatVi(delta.pct)}%
    </span>
  );
}

function formatVi(value: number): string {
  const decimals = Math.abs(value) > 0 && Math.abs(value) < 0.01 ? 4 : 2;
  return value.toLocaleString("vi-VN", { maximumFractionDigits: decimals });
}

function formatAxisTick(value: number): string {
  const abs = Math.abs(value);
  if (abs >= 1_000_000_000) return `${(value / 1_000_000_000).toLocaleString("vi-VN", { maximumFractionDigits: 1 })}B`;
  if (abs >= 1_000_000) return `${(value / 1_000_000).toLocaleString("vi-VN", { maximumFractionDigits: 1 })}M`;
  if (abs >= 10_000) return `${(value / 1_000).toLocaleString("vi-VN", { maximumFractionDigits: 1 })}k`;
  return formatVi(value);
}

function truncateLabel(value: string, maxLen = 18): string {
  const text = String(value);
  return text.length > maxLen ? `${text.slice(0, maxLen - 1)}…` : text;
}

function isAdditiveOutput(output: Output): boolean {
  if (output.metric_definition?.additive !== undefined) return output.metric_definition.additive;
  const agg = output.metric_definition?.aggregation?.toLowerCase();
  if (agg) return ["sum", "count", "count_distinct"].includes(agg);
  const sig = `${output.metric_definition?.formula || ""} ${output.metric_definition?.label || ""} ${output.plan?.title || ""}`.toLowerCase();
  return !/(?:\bavg\b|\bratio\b|\/|trung bình|bình quân|đơn giá|tỷ lệ)/.test(sig);
}

function isTemporalOutput(output: Output, points: Series): boolean {
  if (output.result?.temporal !== undefined) return output.result.temporal;
  const dim = (output.result?.dimension_label || "").toLowerCase();
  if (/(?:tháng|quý|năm|ngày|month|quarter|year|date|time)/.test(dim)) return true;
  return points.length > 0 && points.every(p => /^(?:Q[1-4]|quý\s*[1-4]|\d{4}(?:-\d{2})?)$/i.test(String(p.label).trim()));
}

function ChartTooltip({
  active,
  payload,
  label,
  unit,
  total,
  additive = true,
}: {
  active?: boolean;
  payload?: Array<{ value?: number; name?: string; payload?: { label?: string } }>;
  label?: string;
  unit?: string;
  total?: number;
  additive?: boolean;
}) {
  if (!active || !payload?.length) return null;
  const item = payload[0];
  const val = typeof item.value === "number" ? item.value : Number(item.value ?? 0);
  const title = label || item.payload?.label || item.name || "";
  const pct = additive && total && total > 0 ? ((val / total) * 100).toLocaleString("vi-VN", { maximumFractionDigits: 1 }) : null;

  return (
    <div className="chart-tooltip">
      <strong>{title}</strong>
      <div>
        {formatVi(val)} {unit || ""}
        {pct !== null ? ` (${pct}%)` : ""}
      </div>
    </div>
  );
}

function TreemapTile(props: {
  x?: number;
  y?: number;
  width?: number;
  height?: number;
  index?: number;
  name?: string;
  value?: number;
  _dimmed?: boolean;
}) {
  const { x = 0, y = 0, width = 0, height = 0, index = 0, name = "", value = 0, _dimmed } = props;
  if (width <= 6 || height <= 6) return null;
  const fill = CHART_COLORS[index % CHART_COLORS.length];
  return (
    <g>
      <rect
        x={x}
        y={y}
        width={width}
        height={height}
        rx={4}
        fill={fill}
        fillOpacity={_dimmed ? 0.3 : 0.9}
        stroke="var(--surface)"
        strokeWidth={2}
      />
      {width > 64 && height > 34 && (
        <text x={x + 8} y={y + 20} fill="#ffffff" fontSize={12} fontWeight={600}>
          {truncateLabel(String(name), Math.max(6, Math.floor((width - 14) / 7)))}
        </text>
      )}
      {width > 64 && height > 52 && (
        <text x={x + 8} y={y + 38} fill="#ffffff" fillOpacity={0.9} fontSize={11}>
          {formatAxisTick(Number(value))}
        </text>
      )}
    </g>
  );
}

function RightRefLabel({
  viewBox,
  text,
  color,
  offsetY = 0,
}: {
  viewBox?: { x?: number; y?: number; width?: number };
  text: string;
  color: string;
  offsetY?: number;
}) {
  const rx = (viewBox?.x ?? 0) + (viewBox?.width ?? 0);
  const ly = viewBox?.y ?? 0;
  const ty = ly + offsetY;
  return (
    <g aria-hidden="true">
      <circle cx={rx} cy={ly} r={2.4} fill={color} />
      <polyline
        points={`${rx},${ly} ${rx + 6},${ly} ${rx + 12},${ty}`}
        fill="none"
        stroke={color}
        strokeWidth={1.3}
        strokeOpacity={0.85}
      />
      <text
        x={rx + 15}
        y={ty}
        fill={color}
        fontSize={11}
        fontWeight={700}
        dominantBaseline="middle"
        textAnchor="start"
      >
        {text}
      </text>
    </g>
  );
}

function ChartPanel({
  title,
  data,
  chart,
  unit,
  reason,
  totalValue,
  additive = true,
  activeCrossFilter,
  onSelectLabel,
  onChangeChart,
  embedded = false,
}: {
  title: string;
  data: Series;
  chart: ChartKind;
  unit?: string;
  reason?: string;
  totalValue?: number;
  additive?: boolean;
  activeCrossFilter?: string | null;
  onSelectLabel?: (label: string) => void;
  onChangeChart?: (next: ChartKind) => void;
  embedded?: boolean;
}) {
  if (!data.length && chart !== "kpi_card") return null;
  const effectiveChart: ChartKind = chart;

  const filteredData = activeCrossFilter && data.some(d => d.label === activeCrossFilter)
    ? data.map((d, idx) => ({ ...d, _idx: idx + 1, _dimmed: d.label !== activeCrossFilter }))
    : data.map((d, idx) => ({ ...d, _idx: idx + 1, _dimmed: false }));

  const sumValues = filteredData.reduce((acc, item) => acc + Math.max(0, Number(item.value || 0)), 0);
  const meanValue = filteredData.length > 0
    ? filteredData.reduce((acc, item) => acc + Number(item.value || 0), 0) / filteredData.length
    : 0;
  const composedData = filteredData.map(item => ({ ...item, avg: Number(meanValue.toFixed(2)) }));
  const funnelData = [...filteredData]
    .sort((a, b) => Number(b.value) - Number(a.value))
    .map((item, idx) => ({ ...item, fill: CHART_COLORS[idx % CHART_COLORS.length] }));
  const treemapData = filteredData
    .filter(item => Number(item.value) > 0)
    .map(item => ({ name: item.label, value: Number(item.value), _dimmed: item._dimmed }));
  const peakEntry = filteredData.length > 1
    ? filteredData.reduce((best, cur) => (Number(cur.value) > Number(best.value) ? cur : best), filteredData[0])
    : null;
  const peakLabel = peakEntry && Number(peakEntry.value) > 0 ? peakEntry.label : null;
  const peakValue = peakLabel && peakEntry ? Number(peakEntry.value) : null;
  const refClose = peakValue !== null && filteredData.length > 1
    && Math.abs(peakValue - meanValue) / Math.max(Math.abs(peakValue), 1) < 0.16;
  const peakOffsetY = refClose ? -9 : 0;
  const meanOffsetY = refClose ? 10 : 0;
  const rightMargin = peakValue !== null || filteredData.length > 1 ? 98 : 12;
  const horizontalHeight = Math.max(260, Math.min(540, filteredData.length * 36));
  const activeInData = !!activeCrossFilter && data.some(d => d.label === activeCrossFilter);
  const kpiHeadline = totalValue !== undefined ? totalValue : sumValues;
  // Line/area/composed charts: a click anywhere picks the hovered category.
  const onChartClick = onSelectLabel ? (state: unknown) => {
    const s = state as { activeLabel?: string | number | null; activeIndex?: string | number | null } | null;
    let label = s?.activeLabel != null ? String(s.activeLabel) : null;
    if (label === null && s?.activeIndex != null) label = filteredData[Number(s.activeIndex)]?.label ?? null;
    if (label) onSelectLabel(label);
  } : undefined;
  const clickStyle = onSelectLabel ? { cursor: "pointer" } : undefined;

  return (
    <div className={embedded ? "embedded-chart-wrap" : "panel chart-main-panel"}>
      {!embedded && (
        <div className="row between chart-panel-head">
          <h3>{title}</h3>
          <div className="row chart-panel-controls">
            {onChangeChart ? (
              <>
                <div className="chart-quick-pills" role="group" aria-label={`Chuyển nhanh biểu đồ cho ${title}`}>
                  {QUICK_SWITCH_CHARTS.map(item => (
                    <button
                      key={item.kind}
                      type="button"
                      className={`chart-quick-pill ${effectiveChart === item.kind ? "active" : ""}`}
                      aria-pressed={effectiveChart === item.kind}
                      onClick={() => onChangeChart(item.kind)}
                    >
                      {item.shortLabel}
                    </button>
                  ))}
                </div>
                <select
                  aria-label={`Kiểu biểu đồ cho ${title}`}
                  className="compact-chart-select"
                  value={effectiveChart}
                  onChange={e => onChangeChart(e.target.value as ChartKind)}
                >
                  {SWITCHABLE_CHARTS.map(kind => (
                    <option key={kind} value={kind}>{CHART_LABELS[kind]}</option>
                  ))}
                </select>
              </>
            ) : (
              <span className="version-badge">{CHART_LABELS[effectiveChart]}</span>
            )}
          </div>
        </div>
      )}
      {!embedded && reason && <p className="hint chart-reason">{reason}</p>}

      {effectiveChart === "kpi_card" ? (
        <div className="kpi-big-card">
          <div className="kpi-big-value">
            <strong className="tabular">{formatVi(kpiHeadline)}</strong>
            {unit && <span>{unit}</span>}
          </div>
          {peakEntry && (
            <p className="hint flush">
              Cao nhất: <strong>{peakEntry.label}</strong> ({formatVi(Number(peakEntry.value))} {unit || ""}) · Trung bình nhóm: {formatVi(meanValue)} {unit || ""}
            </p>
          )}
        </div>
      ) : effectiveChart === "table" ? (
        <div className="chart-data-table-wrap">
          <table className="chart-data-table">
            <thead>
              <tr>
                <th scope="col">#</th>
                <th scope="col">Nhóm</th>
                <th scope="col">Giá trị ({unit || "—"})</th>
                {additive && <th scope="col">Tỷ trọng</th>}
              </tr>
            </thead>
            <tbody>
              {filteredData.map((entry, idx) => {
                const pct = sumValues > 0 ? ((Math.max(0, entry.value) / sumValues) * 100).toLocaleString("vi-VN", { maximumFractionDigits: 1 }) : "0";
                const isSelected = activeCrossFilter === entry.label;
                return (
                  <tr
                    key={entry.label}
                    className={isSelected ? "active-row" : undefined}
                    onClick={() => onSelectLabel?.(entry.label)}
                    style={clickStyle}
                  >
                    <td>{idx + 1}</td>
                    <td>{entry.label}</td>
                    <td className="tabular"><strong>{formatVi(entry.value)}</strong></td>
                    {additive && <td className="tabular">{pct}%</td>}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : effectiveChart === "donut" || effectiveChart === "pie" ? (
        <div className="donut-wrap">
          <div className="chart donut-chart">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart accessibilityLayer>
                <Tooltip content={<ChartTooltip unit={unit} total={sumValues} additive={additive} />} />
                <Pie
                  data={filteredData}
                  dataKey="value"
                  nameKey="label"
                  innerRadius={effectiveChart === "donut" ? 52 : 0}
                  outerRadius={88}
                  paddingAngle={effectiveChart === "donut" ? 2 : 1}
                  onClick={(entry: unknown) => {
                    const e = entry as { label?: string; payload?: { label?: string } };
                    const lbl = e?.label ?? e?.payload?.label;
                    if (lbl) onSelectLabel?.(String(lbl));
                  }}
                >
                  {filteredData.map((entry, idx) => (
                    <Cell
                      key={entry.label}
                      fill={CHART_COLORS[idx % CHART_COLORS.length]}
                      fillOpacity={entry._dimmed ? 0.28 : 1}
                      style={{ cursor: onSelectLabel ? "pointer" : "default" }}
                    />
                  ))}
                </Pie>
              </PieChart>
            </ResponsiveContainer>
          </div>
          <ul className="donut-legend" aria-label={`Chú giải ${title}`}>
            {filteredData.map((entry, idx) => {
              const pct = sumValues > 0 ? ((entry.value / sumValues) * 100).toLocaleString("vi-VN", { maximumFractionDigits: 1 }) : "0";
              return (
                <li key={entry.label}>
                  <button
                    type="button"
                    aria-pressed={activeCrossFilter === entry.label}
                    className={`donut-legend-item ${entry._dimmed ? "dimmed" : ""}`}
                    onClick={() => onSelectLabel?.(entry.label)}
                  >
                    <span>
                      <span className="donut-swatch" style={{ background: CHART_COLORS[idx % CHART_COLORS.length] }} />
                      {entry.label}
                    </span>
                    <strong className="tabular">{formatVi(entry.value)}{additive ? ` (${pct}%)` : ""}</strong>
                  </button>
                </li>
              );
            })}
          </ul>
        </div>
      ) : (
        <div className="chart" style={effectiveChart === "horizontal_bar" ? { height: horizontalHeight } : undefined}>
          <ResponsiveContainer width="100%" height="100%">
            {effectiveChart === "composed" ? (
              <ComposedChart data={composedData} accessibilityLayer margin={{ top: 18, right: 12, left: 0, bottom: 4 }} onClick={onChartClick} style={clickStyle}>
                <CartesianGrid stroke="var(--chart-grid)" vertical={false} />
                <XAxis dataKey="label" tickLine={false} axisLine={false} tickFormatter={v => truncateLabel(String(v), 14)} tick={{ fill: "var(--chart-axis)", fontSize: 12 }} />
                <YAxis tickLine={false} axisLine={false} tickFormatter={formatAxisTick} tick={{ fill: "var(--chart-axis)", fontSize: 12 }} />
                <Tooltip content={<ChartTooltip unit={unit} />} />
                <Legend />
                <Bar dataKey="value" name={title} fill="var(--chart-bar)" radius={[6, 6, 2, 2]} />
                <Line type="monotone" dataKey="avg" name="Trung bình" stroke="var(--chart-highlight)" strokeWidth={2} dot={false} strokeDasharray="5 4" />
              </ComposedChart>
            ) : effectiveChart === "scatter" ? (
              <ScatterChart accessibilityLayer margin={{ top: 18, right: 16, left: 0, bottom: 8 }}>
                <CartesianGrid stroke="var(--chart-grid)" />
                <XAxis
                  type="number"
                  dataKey="_idx"
                  name="Nhóm"
                  domain={[0.5, filteredData.length + 0.5]}
                  tickCount={Math.min(filteredData.length, 8)}
                  tickFormatter={v => truncateLabel(filteredData[Math.round(Number(v)) - 1]?.label || "", 10)}
                  tick={{ fill: "var(--chart-axis)", fontSize: 11 }}
                />
                <YAxis type="number" dataKey="value" name="Giá trị" tickFormatter={formatAxisTick} tick={{ fill: "var(--chart-axis)", fontSize: 12 }} />
                <ZAxis range={[90, 220]} />
                <Tooltip content={<ChartTooltip unit={unit} />} />
                <Scatter
                  data={filteredData}
                  fill="var(--chart-bar)"
                  onClick={(entry: unknown) => {
                    const e = entry as { label?: string; payload?: { label?: string } };
                    const lbl = e?.label ?? e?.payload?.label;
                    if (lbl) onSelectLabel?.(String(lbl));
                  }}
                >
                  {filteredData.map((entry, idx) => (
                    <Cell
                      key={entry.label}
                      fill={CHART_COLORS[idx % CHART_COLORS.length]}
                      fillOpacity={entry._dimmed ? 0.28 : 0.9}
                      style={{ cursor: onSelectLabel ? "pointer" : "default" }}
                    />
                  ))}
                </Scatter>
              </ScatterChart>
            ) : effectiveChart === "radar" ? (
              <RadarChart data={filteredData} cx="50%" cy="50%" outerRadius="72%">
                <PolarGrid stroke="var(--chart-grid)" />
                <PolarAngleAxis dataKey="label" tickFormatter={v => truncateLabel(String(v), 14)} tick={{ fill: "var(--chart-axis)", fontSize: 11 }} />
                <PolarRadiusAxis tickFormatter={formatAxisTick} tick={{ fill: "var(--chart-axis)", fontSize: 10 }} />
                <Tooltip content={<ChartTooltip unit={unit} />} />
                <Radar name={title} dataKey="value" stroke="var(--chart-bar)" fill="var(--chart-bar)" fillOpacity={0.32} />
              </RadarChart>
            ) : effectiveChart === "treemap" ? (
              <Treemap
                data={treemapData}
                dataKey="value"
                nameKey="name"
                stroke="var(--surface)"
                content={<TreemapTile />}
                onClick={(entry: unknown) => {
                  const e = entry as { name?: string };
                  if (e?.name) onSelectLabel?.(String(e.name));
                }}
              >
                <Tooltip content={<ChartTooltip unit={unit} total={sumValues} additive={additive} />} />
              </Treemap>
            ) : effectiveChart === "funnel" ? (
              <FunnelChart margin={{ top: 10, right: 20, bottom: 10, left: 20 }}>
                <Tooltip content={<ChartTooltip unit={unit} total={sumValues} additive={additive} />} />
                <Funnel
                  dataKey="value"
                  data={funnelData}
                  isAnimationActive={false}
                  onClick={(entry: unknown) => {
                    const e = entry as { label?: string; payload?: { label?: string } };
                    const lbl = e?.label ?? e?.payload?.label;
                    if (lbl) onSelectLabel?.(String(lbl));
                  }}
                >
                  <LabelList position="right" fill="var(--chart-axis)" stroke="none" dataKey="label" formatter={v => truncateLabel(String(v), 16)} />
                </Funnel>
              </FunnelChart>
            ) : effectiveChart === "line" ? (
              <LineChart data={filteredData} accessibilityLayer margin={{ top: 18, right: rightMargin, left: 0, bottom: 4 }} onClick={onChartClick} style={clickStyle}>
                <CartesianGrid stroke="var(--chart-grid)" vertical={false} />
                <XAxis dataKey="label" tickLine={false} axisLine={false} tick={{ fill: "var(--chart-axis)", fontSize: 12 }} />
                <YAxis tickLine={false} axisLine={false} tickFormatter={formatAxisTick} tick={{ fill: "var(--chart-axis)", fontSize: 12 }} />
                <Tooltip content={<ChartTooltip unit={unit} />} />
                {peakValue !== null && (
                  <ReferenceLine
                    y={peakValue}
                    stroke="var(--chart-highlight)"
                    strokeDasharray="5 4"
                    strokeWidth={1.5}
                    strokeOpacity={0.85}
                    label={<RightRefLabel text={`Đỉnh: ${formatVi(peakValue)}`} color="var(--chart-highlight)" offsetY={peakOffsetY} />}
                  />
                )}
                {filteredData.length > 1 && (
                  <ReferenceLine
                    y={meanValue}
                    stroke="var(--muted-ink)"
                    strokeDasharray="3 3"
                    strokeWidth={1.2}
                    strokeOpacity={0.75}
                    label={<RightRefLabel text={`TB${!additive ? " nhóm" : ""}: ${formatVi(meanValue)}`} color="var(--muted-ink)" offsetY={meanOffsetY} />}
                  />
                )}
                {activeInData && <ReferenceLine x={activeCrossFilter!} stroke="var(--accent)" strokeWidth={1.5} />}
                <Line type="monotone" dataKey="value" stroke="var(--chart-bar)" strokeWidth={2.5} dot={{ fill: "var(--chart-bar)", r: 3.5 }} activeDot={{ r: 5, fill: "var(--chart-highlight)" }} />
              </LineChart>
            ) : effectiveChart === "area" ? (
              <AreaChart data={filteredData} accessibilityLayer margin={{ top: 18, right: rightMargin, left: 0, bottom: 4 }} onClick={onChartClick} style={clickStyle}>
                <CartesianGrid stroke="var(--chart-grid)" vertical={false} />
                <XAxis dataKey="label" tickLine={false} axisLine={false} tick={{ fill: "var(--chart-axis)", fontSize: 12 }} />
                <YAxis tickLine={false} axisLine={false} tickFormatter={formatAxisTick} tick={{ fill: "var(--chart-axis)", fontSize: 12 }} />
                <Tooltip content={<ChartTooltip unit={unit} />} />
                {peakValue !== null && (
                  <ReferenceLine
                    y={peakValue}
                    stroke="var(--chart-highlight)"
                    strokeDasharray="5 4"
                    strokeWidth={1.5}
                    strokeOpacity={0.85}
                    label={<RightRefLabel text={`Đỉnh: ${formatVi(peakValue)}`} color="var(--chart-highlight)" offsetY={peakOffsetY} />}
                  />
                )}
                {filteredData.length > 1 && (
                  <ReferenceLine
                    y={meanValue}
                    stroke="var(--muted-ink)"
                    strokeDasharray="3 3"
                    strokeWidth={1.2}
                    strokeOpacity={0.75}
                    label={<RightRefLabel text={`TB${!additive ? " nhóm" : ""}: ${formatVi(meanValue)}`} color="var(--muted-ink)" offsetY={meanOffsetY} />}
                  />
                )}
                {activeInData && <ReferenceLine x={activeCrossFilter!} stroke="var(--accent)" strokeWidth={1.5} />}
                <Area type="monotone" dataKey="value" stroke="var(--chart-bar)" fill="var(--chart-area-fill)" strokeWidth={2.5} />
              </AreaChart>
            ) : effectiveChart === "horizontal_bar" ? (
              <BarChart data={filteredData} layout="vertical" accessibilityLayer margin={{ top: 16, right: 20, left: 4, bottom: 4 }}>
                <CartesianGrid stroke="var(--chart-grid)" horizontal={false} />
                <XAxis type="number" tickLine={false} axisLine={false} tickFormatter={formatAxisTick} tick={{ fill: "var(--chart-axis)", fontSize: 12 }} />
                <YAxis
                  dataKey="label"
                  type="category"
                  width={124}
                  tickLine={false}
                  axisLine={false}
                  tickFormatter={v => truncateLabel(String(v), 17)}
                  tick={{ fill: "var(--chart-axis)", fontSize: 12 }}
                />
                <Tooltip cursor={{ fill: "var(--accent-soft)" }} content={<ChartTooltip unit={unit} />} />
                {peakValue !== null && (
                  <ReferenceLine
                    x={peakValue}
                    stroke="var(--chart-highlight)"
                    strokeDasharray="5 4"
                    strokeWidth={1.5}
                    strokeOpacity={0.85}
                  />
                )}
                {filteredData.length > 1 && (
                  <ReferenceLine
                    x={meanValue}
                    stroke="var(--muted-ink)"
                    strokeDasharray="3 3"
                    strokeWidth={1.2}
                    strokeOpacity={0.75}
                  />
                )}
                <Bar
                  dataKey="value"
                  radius={[2, 7, 7, 2]}
                  onClick={(entry: unknown) => {
                    const e = entry as { label?: string; payload?: { label?: string } };
                    const lbl = e?.label ?? e?.payload?.label;
                    if (lbl) onSelectLabel?.(String(lbl));
                  }}
                >
                  {filteredData.map(entry => {
                    const isHighlight = activeCrossFilter ? entry.label === activeCrossFilter : entry.label === peakLabel;
                    return (
                      <Cell
                        key={entry.label}
                        fill={isHighlight ? "var(--chart-highlight)" : "var(--chart-bar)"}
                        fillOpacity={entry._dimmed ? 0.28 : 1}
                        style={{ cursor: onSelectLabel ? "pointer" : "default" }}
                      />
                    );
                  })}
                </Bar>
              </BarChart>
            ) : (
              <BarChart data={filteredData} accessibilityLayer margin={{ top: 18, right: rightMargin, left: 0, bottom: 4 }}>
                <CartesianGrid stroke="var(--chart-grid)" vertical={false} />
                <XAxis dataKey="label" tickLine={false} axisLine={false} tickFormatter={v => truncateLabel(String(v), 16)} tick={{ fill: "var(--chart-axis)", fontSize: 12 }} />
                <YAxis tickLine={false} axisLine={false} tickFormatter={formatAxisTick} tick={{ fill: "var(--chart-axis)", fontSize: 12 }} />
                <Tooltip cursor={{ fill: "var(--accent-soft)" }} content={<ChartTooltip unit={unit} />} />
                {peakValue !== null && (
                  <ReferenceLine
                    y={peakValue}
                    stroke="var(--chart-highlight)"
                    strokeDasharray="5 4"
                    strokeWidth={1.5}
                    strokeOpacity={0.85}
                    label={<RightRefLabel text={`Đỉnh: ${formatVi(peakValue)}`} color="var(--chart-highlight)" offsetY={peakOffsetY} />}
                  />
                )}
                {filteredData.length > 1 && (
                  <ReferenceLine
                    y={meanValue}
                    stroke="var(--muted-ink)"
                    strokeDasharray="3 3"
                    strokeWidth={1.2}
                    strokeOpacity={0.75}
                    label={<RightRefLabel text={`TB${!additive ? " nhóm" : ""}: ${formatVi(meanValue)}`} color="var(--muted-ink)" offsetY={meanOffsetY} />}
                  />
                )}
                <Bar
                  dataKey="value"
                  radius={[7, 7, 2, 2]}
                  onClick={(entry: unknown) => {
                    const e = entry as { label?: string; payload?: { label?: string } };
                    const lbl = e?.label ?? e?.payload?.label;
                    if (lbl) onSelectLabel?.(String(lbl));
                  }}
                >
                  {filteredData.map(entry => {
                    const isHighlight = activeCrossFilter ? entry.label === activeCrossFilter : entry.label === peakLabel;
                    return (
                      <Cell
                        key={entry.label}
                        fill={isHighlight ? "var(--chart-highlight)" : "var(--chart-bar)"}
                        fillOpacity={entry._dimmed ? 0.28 : 1}
                        style={{ cursor: onSelectLabel ? "pointer" : "default" }}
                      />
                    );
                  })}
                </Bar>
              </BarChart>
            )}
          </ResponsiveContainer>
        </div>
      )}
    </div>
  );
}

function CompanionAnalyticsPanel({
  points,
  stats,
  unit,
  additive = true,
  temporal = true,
  activeCrossFilter,
  onSelectLabel,
}: {
  points: Series;
  stats: SeriesStats;
  unit?: string;
  additive?: boolean;
  temporal?: boolean;
  activeCrossFilter?: string | null;
  onSelectLabel?: (label: string) => void;
}) {
  const [tab, setTab] = useState<"ranking" | "distribution" | "delta">("ranking");
  const effectiveTab = (tab === "distribution" && !additive) || (tab === "delta" && !temporal) ? "ranking" : tab;
  const ranked = [...stats.periodDeltas].sort((a, b) => b.value - a.value);
  const maxPositive = Math.max(...ranked.map(item => Math.max(0, item.value)), 1);
  const positivePoints = points.filter(item => Number(item.value) > 0);
  const positiveSum = positivePoints.reduce((acc, item) => acc + Number(item.value), 0);
  const deltaRows = stats.periodDeltas.filter(item => item.diff !== null);

  return (
    <div className="panel companion-panel">
      <div className="row between companion-head">
        <h3>Phân tích chi tiết</h3>
        <div className="view-mode-switch companion-tabs" role="tablist" aria-label="Chế độ phân tích phụ">
          <button
            type="button"
            role="tab"
            aria-selected={effectiveTab === "ranking"}
            className={`view-mode-switch-btn ${effectiveTab === "ranking" ? "active" : ""}`}
            onClick={() => setTab("ranking")}
          >
            Xếp hạng
          </button>
          {additive && (
            <button
              type="button"
              role="tab"
              aria-selected={effectiveTab === "distribution"}
              className={`view-mode-switch-btn ${effectiveTab === "distribution" ? "active" : ""}`}
              onClick={() => setTab("distribution")}
            >
              Phân bổ
            </button>
          )}
          {temporal && (
            <button
              type="button"
              role="tab"
              aria-selected={effectiveTab === "delta"}
              className={`view-mode-switch-btn ${effectiveTab === "delta" ? "active" : ""}`}
              onClick={() => setTab("delta")}
            >
              Biến động
            </button>
          )}
        </div>
      </div>

      {effectiveTab === "ranking" ? (
        <div className="ranking-list">
          {ranked.map((item, idx) => {
            const widthPct = Math.max(4, Math.round((Math.max(0, item.value) / maxPositive) * 100));
            const isSelected = activeCrossFilter === item.label;
            const vsAvg = item.vsAvgPct;
            const rowBody = (
              <>
                <div className="ranking-row-top">
                  <span className="ranking-row-label">
                    <span className={`ranking-rank ${idx === 0 ? "top" : ""}`}>#{idx + 1}</span>
                    <strong>{item.label}</strong>
                  </span>
                  <span className="ranking-row-metrics tabular">
                    <strong>{formatVi(item.value)}</strong>
                    {vsAvg !== null && (
                      <small className={vsAvg >= 0 ? "text-up" : "text-down"}>
                        {vsAvg >= 0 ? "+" : ""}{vsAvg.toLocaleString("vi-VN", { maximumFractionDigits: 1 })}% TB
                      </small>
                    )}
                  </span>
                </div>
                <div className="ranking-bar">
                  <span style={{ width: `${widthPct}%` }} />
                </div>
              </>
            );
            return onSelectLabel ? (
              <button
                key={item.label}
                type="button"
                className={`ranking-row clickable ${isSelected ? "active" : ""}`}
                onClick={() => onSelectLabel(item.label)}
              >
                {rowBody}
              </button>
            ) : (
              <div key={item.label} className={`ranking-row ${isSelected ? "active" : ""}`}>
                {rowBody}
              </div>
            );
          })}
        </div>
      ) : effectiveTab === "distribution" ? (
        positivePoints.length === 0 ? (
          <p className="hint">Không có giá trị dương để hiển thị phân bổ tỷ trọng.</p>
        ) : (
          <div className="companion-donut-wrap">
            <div className="companion-donut-chart">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart accessibilityLayer>
                  <Tooltip content={<ChartTooltip unit={unit} total={positiveSum} />} />
                  <Pie
                    data={positivePoints}
                    dataKey="value"
                    nameKey="label"
                    innerRadius={44}
                    outerRadius={72}
                    paddingAngle={2}
                    onClick={(entry: unknown) => {
                      const e = entry as { label?: string; payload?: { label?: string } };
                      const lbl = e?.label ?? e?.payload?.label;
                      if (lbl) onSelectLabel?.(String(lbl));
                    }}
                  >
                    {positivePoints.map((entry, idx) => (
                      <Cell
                        key={entry.label}
                        fill={CHART_COLORS[idx % CHART_COLORS.length]}
                        fillOpacity={activeCrossFilter && activeCrossFilter !== entry.label ? 0.3 : 1}
                        style={{ cursor: onSelectLabel ? "pointer" : "default" }}
                      />
                    ))}
                  </Pie>
                </PieChart>
              </ResponsiveContainer>
            </div>
            <ul className="donut-legend compact-legend">
              {positivePoints.slice(0, 6).map((entry, idx) => {
                const pct = positiveSum > 0 ? ((entry.value / positiveSum) * 100).toLocaleString("vi-VN", { maximumFractionDigits: 1 }) : "0";
                return (
                  <li key={entry.label}>
                    <button
                      type="button"
                      className={`donut-legend-item ${activeCrossFilter && activeCrossFilter !== entry.label ? "dimmed" : ""}`}
                      onClick={() => onSelectLabel?.(entry.label)}
                    >
                      <span>
                        <span className="donut-swatch" style={{ background: CHART_COLORS[idx % CHART_COLORS.length] }} />
                        {entry.label}
                      </span>
                      <strong className="tabular">{pct}%</strong>
                    </button>
                  </li>
                );
              })}
            </ul>
          </div>
        )
      ) : deltaRows.length === 0 ? (
        <p className="hint">Cần ít nhất 2 kỳ/nhóm dữ liệu để tính biến động giữa các kỳ.</p>
      ) : (
        <div className="companion-delta-chart">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={deltaRows} accessibilityLayer margin={{ top: 12, right: 8, left: 0, bottom: 4 }}>
              <CartesianGrid stroke="var(--chart-grid)" vertical={false} />
              <XAxis dataKey="label" tickLine={false} axisLine={false} tickFormatter={v => truncateLabel(String(v), 10)} tick={{ fill: "var(--chart-axis)", fontSize: 11 }} />
              <YAxis tickLine={false} axisLine={false} tickFormatter={formatAxisTick} tick={{ fill: "var(--chart-axis)", fontSize: 11 }} />
              <ReferenceLine y={0} stroke="var(--line-strong)" />
              <Tooltip content={<ChartTooltip unit={unit} />} />
              <Bar dataKey="diff" name="Biến động" radius={[4, 4, 4, 4]}>
                {deltaRows.map(entry => (
                  <Cell
                    key={entry.label}
                    fill={(entry.diff ?? 0) >= 0 ? "var(--success)" : "var(--danger)"}
                    fillOpacity={activeCrossFilter && activeCrossFilter !== entry.label ? 0.35 : 0.9}
                    style={{ cursor: onSelectLabel ? "pointer" : "default" }}
                    onClick={() => onSelectLabel?.(entry.label)}
                  />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </div>
  );
}

type TableSortKey = "index" | "label" | "value" | "diff" | "vsAvgPct";

function InteractiveDataTable({
  rows,
  sum,
  max,
  unit,
  title,
  additive = true,
  temporal = true,
  activeCrossFilter,
  onSelectLabel,
}: {
  rows: PeriodRow[];
  sum: number;
  max: number;
  unit?: string;
  title: string;
  additive?: boolean;
  temporal?: boolean;
  activeCrossFilter?: string | null;
  onSelectLabel?: (label: string) => void;
}) {
  const [search, setSearch] = useState("");
  const [sortKey, setSortKey] = useState<TableSortKey>("index");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("asc");

  function toggleSort(nextKey: TableSortKey) {
    if (sortKey === nextKey) {
      setSortDir(prev => (prev === "asc" ? "desc" : "asc"));
      return;
    }
    setSortKey(nextKey);
    setSortDir(nextKey === "label" || nextKey === "index" ? "asc" : "desc");
  }

  const needle = search.trim().toLowerCase();
  const visibleRows = [...rows]
    .filter(row => !needle || row.label.toLowerCase().includes(needle))
    .sort((a, b) => {
      const mul = sortDir === "asc" ? 1 : -1;
      if (sortKey === "label") return a.label.localeCompare(b.label, "vi") * mul;
      const valA = a[sortKey] ?? -Infinity;
      const valB = b[sortKey] ?? -Infinity;
      return (Number(valA) - Number(valB)) * mul;
    });

  function exportCsv() {
    const csvCell = (val: unknown) => {
      const text = String(val ?? "");
      const safe = /^[=+\-@\t\r]/.test(text) ? `'${text}` : text;
      return `"${safe.replace(/"/g, '""')}"`;
    };
    const lines = [
      [csvCell("#"), csvCell("Nhóm / Kỳ"), csvCell(`Giá trị (${unit || ""})`), ...(temporal ? [csvCell("Biến động")] : []), csvCell("So với TB (%)")].join(","),
      ...visibleRows.map(row => [
        csvCell(row.index),
        csvCell(row.label),
        csvCell(row.value),
        ...(temporal ? [csvCell(row.diff ?? "")] : []),
        csvCell(row.vsAvgPct !== null ? row.vsAvgPct.toFixed(2) : ""),
      ].join(",")),
    ];
    const url = URL.createObjectURL(new Blob(["\ufeff" + lines.join("\n")], { type: "text/csv;charset=utf-8" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = `${sanitizeFilename(title, "bang-du-lieu")}.csv`;
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  return (
    <div className="panel interactive-table-panel">
      <div className="row between interactive-table-head">
        <div>
          <h3>Bảng số liệu chi tiết</h3>
          <p className="hint flush">{visibleRows.length}/{rows.length} dòng · Bấm tiêu đề cột để sắp xếp</p>
        </div>
        <div className="row interactive-table-tools">
          <input
            type="search"
            className="interactive-table-search"
            placeholder="Tìm nhóm/kỳ…"
            aria-label="Tìm trong bảng số liệu"
            value={search}
            onChange={e => setSearch(e.target.value)}
          />
          <button type="button" className="secondary compact-btn row" onClick={exportCsv}>
            <AnimatedIcon name="download" size={14} />
            <span>CSV</span>
          </button>
        </div>
      </div>

      <div className="chart-data-table-wrap interactive-table-scroll">
        <table className="chart-data-table interactive-table">
          <thead>
            <tr>
              <th scope="col">
                <button type="button" className="sort-th-btn" onClick={() => toggleSort("index")}>
                  # {sortKey === "index" ? (sortDir === "asc" ? "↑" : "↓") : ""}
                </button>
              </th>
              <th scope="col">
                <button type="button" className="sort-th-btn" onClick={() => toggleSort("label")}>
                  Nhóm / Kỳ {sortKey === "label" ? (sortDir === "asc" ? "↑" : "↓") : ""}
                </button>
              </th>
              <th scope="col">
                <button type="button" className="sort-th-btn" onClick={() => toggleSort("value")}>
                  Giá trị ({unit || "—"}) {sortKey === "value" ? (sortDir === "asc" ? "↑" : "↓") : ""}
                </button>
              </th>
              {temporal && (
                <th scope="col">
                  <button type="button" className="sort-th-btn" onClick={() => toggleSort("diff")}>
                    Biến động {sortKey === "diff" ? (sortDir === "asc" ? "↑" : "↓") : ""}
                  </button>
                </th>
              )}
              <th scope="col">
                <button type="button" className="sort-th-btn" onClick={() => toggleSort("vsAvgPct")}>
                  So với TB {sortKey === "vsAvgPct" ? (sortDir === "asc" ? "↑" : "↓") : ""}
                </button>
              </th>
              <th scope="col">{additive ? "Tỷ lệ" : "So với đỉnh"}</th>
            </tr>
          </thead>
          <tbody>
            {visibleRows.map(row => {
              const isSelected = activeCrossFilter === row.label;
              const barPct = max > 0 ? Math.max(4, Math.round((Math.max(0, row.value) / max) * 100)) : 0;
              const sharePct = sum > 0 ? ((Math.max(0, row.value) / sum) * 100).toLocaleString("vi-VN", { maximumFractionDigits: 1 }) : "0";
              return (
                <tr
                  key={row.label}
                  className={isSelected ? "active-row" : undefined}
                  onClick={() => onSelectLabel?.(row.label)}
                  style={onSelectLabel ? { cursor: "pointer" } : undefined}
                >
                  <td className="tabular">{row.index}</td>
                  <td><strong>{row.label}</strong></td>
                  <td className="tabular"><strong>{formatVi(row.value)}</strong></td>
                  {temporal && (
                    <td className="tabular">
                      {row.diff === null ? (
                        <span className="hint">—</span>
                      ) : (
                        <span className={row.diff >= 0 ? "text-up" : "text-down"}>
                          {row.diff >= 0 ? "+" : ""}{formatVi(row.diff)}
                          {row.pct !== null ? ` (${row.diff >= 0 ? "+" : ""}${row.pct.toLocaleString("vi-VN", { maximumFractionDigits: 1 })}%)` : ""}
                        </span>
                      )}
                    </td>
                  )}
                  <td className="tabular">
                    {row.vsAvgPct === null ? "—" : (
                      <span className={row.vsAvgPct >= 0 ? "text-up" : "text-down"}>
                        {row.vsAvgPct >= 0 ? "+" : ""}{row.vsAvgPct.toLocaleString("vi-VN", { maximumFractionDigits: 1 })}%
                      </span>
                    )}
                  </td>
                  <td className="table-bar-cell" title={additive ? `${sharePct}% tổng cộng` : `${barPct}% so với đỉnh`}>
                    <div className="table-mini-bar">
                      <span style={{ width: `${barPct}%` }} />
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}

type CardChartPrefs = Record<string, { quarter?: ChartKind; region?: ChartKind }>;

function cardPrefsStorageKey(dashboardId?: string, versionKey?: string): string | null {
  if (!dashboardId || !versionKey) return null;
  return `nl2dash_card_charts:${dashboardId}:${versionKey}`;
}

function readCardChartPrefs(storageKey: string | null): CardChartPrefs {
  if (!storageKey || typeof window === "undefined") return {};
  try {
    const raw = window.localStorage.getItem(storageKey);
    const parsed = raw ? JSON.parse(raw) : {};
    return parsed && typeof parsed === "object" ? (parsed as CardChartPrefs) : {};
  } catch {
    return {};
  }
}

function writeCardChartPrefs(storageKey: string | null, cardId: string, patch: { quarter?: ChartKind; region?: ChartKind }) {
  if (!storageKey || typeof window === "undefined") return;
  try {
    const current = readCardChartPrefs(storageKey);
    const next: CardChartPrefs = {
      ...current,
      [cardId]: { ...(current[cardId] || {}), ...patch },
    };
    window.localStorage.setItem(storageKey, JSON.stringify(next));
  } catch {
    // Ignore storage errors in restricted contexts.
  }
}

function SingleDashboardBlock({
  output,
  metric,
  titleOverride,
  widgetControls,
  activeCrossFilter,
  onSelectLabel,
  onClearCrossFilter,
  onChangeChart,
  filter,
  compact = false,
  cardId = "primary",
  dashboardId,
  versionKey,
}: {
  output: Output;
  metric?: Catalog["metrics"][string];
  titleOverride?: string;
  widgetControls?: React.ReactNode;
  activeCrossFilter?: string | null;
  onSelectLabel?: (label: string) => void;
  onClearCrossFilter?: () => void;
  onChangeChart?: (next: ChartKind) => void;
  filter?: DashboardFilter;
  compact?: boolean;
  cardId?: string;
  dashboardId?: string;
  versionKey?: string;
}) {
  const storageKey = cardPrefsStorageKey(dashboardId, versionKey);
  const [chartOverrideState, setChartOverrideState] = useState<{ key: string; chart: ChartKind } | null>(null);
  const [subChartState, setSubChartState] = useState<{ key: string; quarter?: ChartKind; region?: ChartKind } | null>(null);
  const result = output.result;
  const plan = output.plan;
  if (!result || !plan) return null;
  const chartKey = `${cardId}:${versionKey ?? ""}:${plan.metric}:${plan.chart}:${output.version ?? ""}`;
  const chartOverride = chartOverrideState?.key === chartKey ? chartOverrideState.chart : null;
  const subKey = `${storageKey ?? "mem"}:${cardId}`;
  const storedPrefs = readCardChartPrefs(storageKey)[cardId] || {};
  const quarterChart = (subChartState?.key === subKey ? subChartState.quarter : undefined) ?? storedPrefs.quarter ?? null;
  const regionChart = (subChartState?.key === subKey ? subChartState.region : undefined) ?? storedPrefs.region ?? null;
  const setQuarterChart = (next: ChartKind) => {
    setSubChartState(prev => ({ ...(prev?.key === subKey ? prev : {}), key: subKey, quarter: next }));
    writeCardChartPrefs(storageKey, cardId, { quarter: next });
  };
  const setRegionChart = (next: ChartKind) => {
    setSubChartState(prev => ({ ...(prev?.key === subKey ? prev : {}), key: subKey, region: next }));
    writeCardChartPrefs(storageKey, cardId, { region: next });
  };
  const handlePrimaryChartChange = (next: ChartKind) => {
    setChartOverrideState({ key: chartKey, chart: next });
    onChangeChart?.(next);
  };
  const anomalies = result.analytics?.anomalies || [];
  const delta = result.analytics?.delta;
  const top = result.analytics?.top;
  const defaultMetricLabel = output.metric_definition?.label || metric?.label || "";
  const customTitle = titleOverride || (plan.title && plan.title !== defaultMetricLabel ? plan.title : "");
  const metricTitle = customTitle || defaultMetricLabel || plan.title;
  const subTitle = customTitle && defaultMetricLabel && customTitle !== defaultMetricLabel
    ? `${defaultMetricLabel}${result.dimension_label ? ` · Theo ${result.dimension_label}` : ""}`
    : result.dimension_label ? `Phân tích theo ${result.dimension_label}` : null;
  const primarySeries: Series = result.series?.length
    ? result.series
    : result.by_quarter?.length
      ? result.by_quarter
      : result.by_region || [];
  const additive = isAdditiveOutput(output);
  const temporal = isTemporalOutput(output, primarySeries);
  const stats = computeSeriesStats(primarySeries);
  const peakDeltaPct = stats.peakPoint && stats.avg !== 0
    ? ((stats.peakPoint.value - stats.avg) / Math.abs(stats.avg)) * 100
    : null;
  const troughAnomaly = stats.troughPoint
    ? anomalies.find(a => a.label === stats.troughPoint?.label)
    : undefined;
  const showQuarterPanel = !sameSeriesData(result.by_quarter, primarySeries) && result.by_quarter.length > 0;
  const showRegionPanel = !sameSeriesData(result.by_region, primarySeries) && result.by_region.length > 0;

  // With page filters, each chart filters its own field; without them, clicks only highlight a group.
  const selectFor = (kind: FilterKind) => {
    if (!filter) return onSelectLabel;
    if (!filter.options[kind].length && !filter.selection[kind]) return undefined;
    return (label: string) => filter.onSelect(kind, label);
  };
  const activeFor = (kind: FilterKind) => (filter ? filter.selection[kind] : activeCrossFilter);

  const insightCard = (
    <div className="panel insight">
      <h3>Nhận định từ dữ liệu</h3>
      <p>{result.insight}</p>
      {anomalies.length > 0 && (
        <div className="warning" role="status">
          <strong>Biến động bất thường:</strong>{" "}
          {anomalies.map(a => `${a.label} (${formatVi(a.value)}, z=${formatVi(a.z_score)})`).join("; ")}
        </div>
      )}
      {output.metric_definition ? (
        <details>
          <summary>Công thức chỉ số</summary>
          <code>{output.metric_definition.formula}</code>
          {output.metric_definition.filters.map(f => <p key={f}>Điều kiện: {f}</p>)}
        </details>
      ) : metric && (
        <details>
          <summary>Công thức chỉ số</summary>
          <p>{metric.definition}</p>
          <code>{metric.formula}</code>
          <p>{metric.lineage.join(" → ")}</p>
        </details>
      )}
      {output.warnings?.map(warning => <p className="warning" key={warning}><strong>Cảnh báo:</strong> {warning}</p>)}
    </div>
  );

  return (
    <div className="dashboard-stack">
      <div className="panel dashboard-hero">
        <div className="row between">
          <div className="eyebrow">
            {plan.region || "Toàn quốc"} · {result.time_scope || plan.quarter || "Toàn bộ thời gian dữ liệu"}
            {result.dimension_label ? ` · ${result.dimension_label}${result.dimension_value ? `: ${result.dimension_value}` : ""}` : ""}
          </div>
          {widgetControls}
        </div>
        <div className="dashboard-hero-head">
          <div>
            <h2 className={subTitle ? "with-sub" : undefined}>{metricTitle}</h2>
            {subTitle && <p className="hint hero-sub">{subTitle}</p>}
          </div>
          <div className="row hero-badges">
            <span className="hero-source-pill" title={`Nguồn: ${result.source}`}>{result.source}</span>
            {anomalies.length > 0 && (
              <span className="kpi-highlight-badge">
                Bất thường: {anomalies[0].label}
              </span>
            )}
            <span className="version-badge">{output.version ? `v${output.version}` : "Preview"}</span>
          </div>
        </div>
        <div className="kpis kpis-analytics">
          <div className="kpi-primary">
            <div className="row between kpi-card-top">
              <div>
                <small>Giá trị tổng hợp</small>
                <div className="row">
                  <strong>{formatVi(result.total)}</strong>
                  <DeltaBadge delta={delta} />
                </div>
                <span>{result.unit}</span>
              </div>
              <MiniSparkline points={primarySeries} />
            </div>
          </div>
          <div>
            <small>Cao nhất (Đỉnh)</small>
            <strong>{stats.peakPoint ? stats.peakPoint.label : top?.label || "—"}</strong>
            <span>
              {stats.peakPoint ? `${formatVi(stats.peakPoint.value)} ${result.unit}` : "—"}
              {peakDeltaPct !== null ? ` · ${peakDeltaPct >= 0 ? "+" : ""}${peakDeltaPct.toLocaleString("vi-VN", { maximumFractionDigits: 1 })}% so với TB` : ""}
            </span>
          </div>
          <div>
            <small>Thấp nhất (Đáy)</small>
            <strong>{stats.troughPoint ? stats.troughPoint.label : "—"}</strong>
            <span>
              {stats.troughPoint ? `${formatVi(stats.troughPoint.value)} ${result.unit}` : "—"}
              {troughAnomaly ? ` · z=${formatVi(troughAnomaly.z_score)}` : ""}
            </span>
          </div>
          <div>
            <small>Trung bình &amp; Biên độ</small>
            <strong>{primarySeries.length ? formatVi(stats.avg) : "—"}</strong>
            <span>
              {primarySeries.length > 1
                ? `Biên độ ${formatVi(stats.spread)} ${result.unit} · ${primarySeries.length} điểm`
                : result.unit}
            </span>
          </div>
        </div>
      </div>

      {!filter && activeCrossFilter && (
        <div className="cross-filter-bar" role="status">
          <span>Đang nhấn mạnh nhóm: <strong>{activeCrossFilter}</strong></span>
          <button type="button" className="secondary compact-btn" onClick={onClearCrossFilter}>Bỏ chọn</button>
        </div>
      )}

      {!compact && primarySeries.length > 0 ? (
        <div className="analytics-split-grid">
          <ChartPanel
            title={result.dimension_label || "Phân tích chính"}
            data={primarySeries}
            chart={chartOverride || plan.chart}
            unit={result.unit}
            reason={plan.chart_reason}
            totalValue={result.total}
            additive={additive}
            activeCrossFilter={activeFor("dimension")}
            onSelectLabel={selectFor("dimension")}
            onChangeChart={handlePrimaryChartChange}
          />
          <CompanionAnalyticsPanel
            points={primarySeries}
            stats={stats}
            unit={result.unit}
            additive={additive}
            temporal={temporal}
            activeCrossFilter={activeFor("dimension")}
            onSelectLabel={selectFor("dimension")}
          />
        </div>
      ) : (
        <ChartPanel
          title={result.dimension_label || "Phân tích"}
          data={primarySeries}
          chart={chartOverride || plan.chart}
          unit={result.unit}
          reason={plan.chart_reason}
          totalValue={result.total}
          additive={additive}
          activeCrossFilter={activeFor("dimension")}
          onSelectLabel={selectFor("dimension")}
          onChangeChart={handlePrimaryChartChange}
        />
      )}

      {(showQuarterPanel || showRegionPanel) && (
        <div className="chartgrid">
          {showQuarterPanel && (
            <ChartPanel
              title="Theo quý"
              data={result.by_quarter}
              chart={quarterChart || (plan.chart === "kpi_card" ? "bar" : plan.chart)}
              unit={result.unit}
              totalValue={result.total}
              additive={additive}
              activeCrossFilter={activeFor("quarter")}
              onSelectLabel={selectFor("quarter")}
              onChangeChart={setQuarterChart}
            />
          )}
          {showRegionPanel && (
            <ChartPanel
              title="Theo khu vực"
              data={result.by_region}
              chart={regionChart || "bar"}
              unit={result.unit}
              totalValue={result.total}
              additive={additive}
              activeCrossFilter={activeFor("region")}
              onSelectLabel={selectFor("region")}
              onChangeChart={setRegionChart}
            />
          )}
        </div>
      )}

      {!compact && primarySeries.length > 0 ? (
        <div className="analytics-bottom-grid">
          <InteractiveDataTable
            rows={stats.periodDeltas}
            sum={stats.sum}
            max={stats.max}
            unit={result.unit}
            title={metricTitle}
            additive={additive}
            temporal={temporal}
            activeCrossFilter={activeFor("dimension")}
            onSelectLabel={selectFor("dimension")}
          />
          {insightCard}
        </div>
      ) : (
        insightCard
      )}
    </div>
  );
}

type CompareAxis = "by_region" | "by_quarter" | "series";

function getAxisData(output: Output, axis: CompareAxis): Series {
  const result = output.result;
  if (!result) return [];
  if (axis === "by_region") return result.by_region || [];
  if (axis === "by_quarter") return result.by_quarter || [];
  return result.series || [];
}

function ExecutiveWidgetCard({
  widget,
  widgetControls,
  activeCrossFilter,
  onSelectLabel,
  onUpdateWidget,
  highlighted,
  versionKey,
}: {
  widget: DashboardWidget;
  widgetControls?: React.ReactNode;
  activeCrossFilter?: string | null;
  onSelectLabel?: (label: string) => void;
  onUpdateWidget?: (widgetId: string, patch: { chart?: ChartKind; axis?: CompareAxis }) => void;
  highlighted?: boolean;
  versionKey?: string;
}) {
  const result = widget.output.result;
  const plan = widget.output.plan;
  const [chartOverrideState, setChartOverrideState] = useState<{ key: string; chart: ChartKind } | null>(null);
  const [axisState, setAxisState] = useState<{ key: string; axis: CompareAxis } | null>(null);
  const defaultAxis: CompareAxis = result?.series?.length
    ? "series"
    : result?.by_quarter?.length
      ? "by_quarter"
      : "by_region";
  const axisKey = `${widget.id}:${versionKey ?? ""}:${widget.axis ?? ""}`;
  const axis = (axisState?.key === axisKey ? axisState.axis : undefined) ?? widget.axis ?? defaultAxis;

  if (!result || !plan) return null;

  const chartKey = `${widget.id}:${versionKey ?? ""}:${plan.chart}`;
  const chartOverride = chartOverrideState?.key === chartKey ? chartOverrideState.chart : null;
  const delta = result.analytics?.delta;
  const top = result.analytics?.top;
  const data = getAxisData(widget.output, axis);
  const fallbackData = data.length ? data : (result.series || result.by_quarter || result.by_region || []);
  const chartKind = chartOverride || plan.chart;
  const additive = isAdditiveOutput(widget.output);

  return (
    <article id={`exec-widget-${widget.id}`} className={`panel exec-card ${highlighted ? "highlighted" : ""}`}>
      <div className="exec-card-head">
        <div>
          <span className="eyebrow">
            {plan.region || "Toàn quốc"} · {result.time_scope || plan.quarter || "Toàn bộ"}
          </span>
          <h3>{widget.title}</h3>
        </div>
        <div className="row wrap">
          <select
            aria-label={`Chiều dữ liệu cho ${widget.title}`}
            className="compact-chart-select"
            value={axis}
            onChange={e => {
              const nextAxis = e.target.value as CompareAxis;
              setAxisState({ key: axisKey, axis: nextAxis });
              onUpdateWidget?.(widget.id, { axis: nextAxis });
            }}
          >
            {!!result.series?.length && <option value="series">{result.dimension_label || "Chiều chính"}</option>}
            {!!result.by_quarter?.length && <option value="by_quarter">Theo quý</option>}
            {!!result.by_region?.length && <option value="by_region">Theo khu vực</option>}
          </select>
          <select
            aria-label={`Kiểu biểu đồ cho ${widget.title}`}
            className="compact-chart-select"
            value={chartKind}
            onChange={e => {
              const nextChart = e.target.value as ChartKind;
              setChartOverrideState({ key: chartKey, chart: nextChart });
              onUpdateWidget?.(widget.id, { chart: nextChart });
            }}
          >
            {SWITCHABLE_CHARTS.map(kind => (
              <option key={kind} value={kind}>{CHART_LABELS[kind]}</option>
            ))}
          </select>
          {widgetControls}
        </div>
      </div>

      <div className="exec-card-kpi">
        <div className="exec-kpi-main">
          <strong className="tabular">{formatVi(result.total)}</strong>
          <span>{result.unit}</span>
          <DeltaBadge delta={delta} />
        </div>
        {top && (
          <span className="exec-top-pill">
            Top: <strong>{top.label}</strong>
            {top.share_pct != null ? ` (${formatVi(top.share_pct)}%)` : ""}
          </span>
        )}
      </div>

      <ChartPanel
        title={widget.title}
        data={fallbackData}
        chart={chartKind}
        unit={result.unit}
        totalValue={result.total}
        additive={additive}
        activeCrossFilter={activeCrossFilter}
        onSelectLabel={onSelectLabel}
        embedded
      />

      {widget.output.warnings?.map(warning => (
        <p className="warning" key={warning}><strong>Cảnh báo:</strong> {warning}</p>
      ))}

      {result.insight && (
        <details className="exec-insight-details">
          <summary>Nhận định nhanh</summary>
          <p>{result.insight}</p>
        </details>
      )}
    </article>
  );
}

export function Dashboard({
  output,
  metric,
  widgets,
  dashboardId,
  versionKey,
  onToggleWidgetSpan,
  onUpdateWidget,
  onChangePrimaryChart,
  onDeleteWidget,
  onReorderWidgets,
  addingWidget = false,
  updating = false,
  filter,
}: {
  output: Output;
  metric?: Catalog["metrics"][string];
  widgets?: DashboardWidget[];
  dashboardId?: string;
  versionKey?: string;
  onToggleWidgetSpan?: (widget: DashboardWidget) => void;
  onUpdateWidget?: (widgetId: string, patch: { chart?: ChartKind; axis?: CompareAxis }) => void;
  onChangePrimaryChart?: (chart: ChartKind) => void;
  onDeleteWidget?: (widgetId: string) => void;
  onReorderWidgets?: (widgetIds: string[]) => void;
  addingWidget?: boolean;
  updating?: boolean;
  filter?: DashboardFilter;
}) {
  const [crossFilter, setCrossFilter] = useState<string | null>(null);
  const [layoutMode, setLayoutMode] = useState<"executive" | "detailed">("executive");
  const [focusedWidgetId, setFocusedWidgetId] = useState<string | null>(null);
  const [dragId, setDragId] = useState<string | null>(null);
  const [dragOverId, setDragOverId] = useState<string | null>(null);
  const handleSelectLabel = (label: string) => setCrossFilter(curr => (curr === label ? null : label));

  function handleDropOn(targetId: string) {
    if (!widgets || !onReorderWidgets || !dragId || dragId === targetId) {
      setDragId(null);
      setDragOverId(null);
      return;
    }
    const ids = widgets.map(w => w.id);
    const fromIdx = ids.indexOf(dragId);
    const toIdx = ids.indexOf(targetId);
    if (fromIdx < 0 || toIdx < 0) return;
    const next = [...ids];
    next.splice(fromIdx, 1);
    next.splice(toIdx, 0, dragId);
    setDragId(null);
    setDragOverId(null);
    onReorderWidgets(next);
  }

  function renderWidgetControls(widget: DashboardWidget) {
    if (!onToggleWidgetSpan && !onDeleteWidget && !onReorderWidgets) return undefined;
    return (
      <div className="widget-actions">
        {onReorderWidgets && (
          <span className="widget-drag-handle" title="Kéo để đổi vị trí widget" aria-hidden="true">
            ⋮⋮
          </span>
        )}
        {onToggleWidgetSpan && (
          <button type="button" className="secondary compact-btn" onClick={() => onToggleWidgetSpan(widget)}>
            {widget.col_span === 2 ? "1 cột" : "2 cột"}
          </button>
        )}
        {onDeleteWidget && (
          <button type="button" className="secondary compact-btn danger-btn row" onClick={() => onDeleteWidget(widget.id)}>
            <AnimatedIcon name="trash" size={13} />
            <span>Gỡ</span>
          </button>
        )}
      </div>
    );
  }

  const wrapWithUpdating = (node: React.ReactNode) => (
    <div className="canvas-updating-wrap">
      {node}
      {updating && (
        <div className="canvas-updating-overlay" role="status" aria-live="polite">
          <div className="canvas-updating-pill row">
            <AnimatedIcon name="loading" size={16} loop autoplay />
            <span>Đang cập nhật biểu đồ…</span>
          </div>
        </div>
      )}
    </div>
  );

  if (widgets && widgets.length > 0) {
    const validWidgets = widgets.filter(w => !w.filter_note && w.output.result && w.output.plan);

    return wrapWithUpdating(
      <div className="dashboard-stack">
        <div className="row between wrap exec-mode-bar">
          <span className="hint flush">
            Đang hiển thị <strong>{widgets.length}</strong> chỉ số / widget{onReorderWidgets ? " · Kéo thẻ để sắp xếp" : ""}
          </span>
          <div className="exec-mode-toggle" role="group" aria-label="Chế độ hiển thị dashboard">
            <button
              type="button"
              className={layoutMode === "executive" ? "active" : ""}
              aria-pressed={layoutMode === "executive"}
              onClick={() => setLayoutMode("executive")}
            >
              Tổng hợp đa chỉ số
            </button>
            <button
              type="button"
              className={layoutMode === "detailed" ? "active" : ""}
              aria-pressed={layoutMode === "detailed"}
              onClick={() => setLayoutMode("detailed")}
            >
              Chi tiết từng khối
            </button>
          </div>
        </div>

        {layoutMode === "executive" ? (
          <>
            {validWidgets.length > 0 && (
              <div className="kpi-compare-strip" aria-label="Đối chiếu nhanh các chỉ số">
                {validWidgets.map((w, idx) => {
                  const res = w.output.result!;
                  const delta = res.analytics?.delta;
                  const top = res.analytics?.top;
                  const share = top?.share_pct ?? null;
                  return (
                    <button
                      key={w.id}
                      type="button"
                      className={`panel kpi-strip-card ${focusedWidgetId === w.id ? "active" : ""}`}
                      onClick={() => {
                        setFocusedWidgetId(w.id);
                        document.getElementById(`exec-widget-${w.id}`)?.scrollIntoView({ behavior: "smooth", block: "nearest" });
                      }}
                    >
                      <div className="row between">
                        <span className="kpi-strip-title">
                          <span className="donut-swatch" style={{ background: CHART_COLORS[idx % CHART_COLORS.length] }} />
                          {w.title}
                        </span>
                        <DeltaBadge delta={delta} />
                      </div>
                      <div className="kpi-strip-value">
                        <strong className="tabular">{formatVi(res.total)}</strong>
                        <span>{res.unit}</span>
                      </div>
                      {top && (
                        <div className="kpi-strip-foot">
                          <span>Dẫn đầu: {top.label}</span>
                          {share !== null && <strong>{formatVi(share)}%</strong>}
                        </div>
                      )}
                      {share !== null && (
                        <div className="kpi-strip-bar" aria-hidden="true">
                          <span style={{ width: `${Math.min(100, Math.max(4, share))}%`, background: CHART_COLORS[idx % CHART_COLORS.length] }} />
                        </div>
                      )}
                    </button>
                  );
                })}
              </div>
            )}

            <div className="widget-grid">
              {widgets.map(widget => {
                const sameDimension = widget.output.result?.dimension_label === output.result?.dimension_label;
                const widgetFilter = filter && !sameDimension
                  ? { ...filter, options: { ...filter.options, dimension: [] }, selection: { ...filter.selection, dimension: null } }
                  : filter;
                const widgetControls = renderWidgetControls(widget);
                const selectFor = widgetFilter
                  ? (label: string) => widgetFilter.onSelect("dimension", label)
                  : handleSelectLabel;
                const activeLabel = widgetFilter ? widgetFilter.selection.dimension : crossFilter;
                const cellClass = [
                  "widget-cell",
                  widget.col_span === 2 ? "span-2" : "span-1",
                  dragId === widget.id ? "dragging" : "",
                  dragOverId === widget.id && dragId !== widget.id ? "drag-over" : "",
                ].filter(Boolean).join(" ");

                return (
                  <div
                    key={widget.id}
                    className={cellClass}
                    draggable={!!onReorderWidgets}
                    onDragStart={() => setDragId(widget.id)}
                    onDragOver={event => {
                      if (!onReorderWidgets) return;
                      event.preventDefault();
                      if (dragOverId !== widget.id) setDragOverId(widget.id);
                    }}
                    onDragLeave={() => {
                      if (dragOverId === widget.id) setDragOverId(null);
                    }}
                    onDrop={event => {
                      event.preventDefault();
                      handleDropOn(widget.id);
                    }}
                    onDragEnd={() => {
                      setDragId(null);
                      setDragOverId(null);
                    }}
                  >
                    {widget.filter_note ? (
                      <div className="panel widget-note" role="status">
                        <div className="row between">
                          <h3>{widget.title}</h3>
                          {widgetControls}
                        </div>
                        <p className="hint flush">{widget.filter_note}</p>
                      </div>
                    ) : (
                      <ExecutiveWidgetCard
                        key={`${widget.id}:${versionKey ?? ""}`}
                        widget={widget}
                        widgetControls={widgetControls}
                        activeCrossFilter={activeLabel}
                        onSelectLabel={selectFor}
                        onUpdateWidget={onUpdateWidget}
                        highlighted={focusedWidgetId === widget.id}
                        versionKey={versionKey}
                      />
                    )}
                  </div>
                );
              })}
              {addingWidget && (
                <div className="widget-cell span-1">
                  <div className="panel widget-loading-card" role="status" aria-live="polite">
                    <AnimatedIcon name="loading" size={20} loop autoplay />
                    <span>Đang thêm biểu đồ mới…</span>
                  </div>
                </div>
              )}
            </div>
          </>
        ) : (
          <div className="widget-grid">
            {widgets.map(widget => {
              // A widget's own breakdown can only drive the page's dimension filter when it is the same dimension.
              const sameDimension = widget.output.result?.dimension_label === output.result?.dimension_label;
              const widgetFilter = filter && !sameDimension
                ? { ...filter, options: { ...filter.options, dimension: [] }, selection: { ...filter.selection, dimension: null } }
                : filter;
              const widgetControls = renderWidgetControls(widget);
              const cellClass = [
                "widget-cell",
                widget.col_span === 2 ? "span-2" : "span-1",
                dragId === widget.id ? "dragging" : "",
                dragOverId === widget.id && dragId !== widget.id ? "drag-over" : "",
              ].filter(Boolean).join(" ");

              return (
                <div
                  key={widget.id}
                  className={cellClass}
                  draggable={!!onReorderWidgets}
                  onDragStart={() => setDragId(widget.id)}
                  onDragOver={event => {
                    if (!onReorderWidgets) return;
                    event.preventDefault();
                    if (dragOverId !== widget.id) setDragOverId(widget.id);
                  }}
                  onDragLeave={() => {
                    if (dragOverId === widget.id) setDragOverId(null);
                  }}
                  onDrop={event => {
                    event.preventDefault();
                    handleDropOn(widget.id);
                  }}
                  onDragEnd={() => {
                    setDragId(null);
                    setDragOverId(null);
                  }}
                >
                  {widget.filter_note ? (
                    <div className="panel widget-note" role="status">
                      <div className="row between">
                        <h3>{widget.title}</h3>
                        {widgetControls}
                      </div>
                      <p className="hint flush">{widget.filter_note}</p>
                    </div>
                  ) : (
                    <SingleDashboardBlock
                      key={`${widget.id}:${versionKey ?? ""}`}
                      output={widget.output}
                      metric={metric}
                      titleOverride={widget.title}
                      activeCrossFilter={crossFilter}
                      onSelectLabel={handleSelectLabel}
                      onClearCrossFilter={() => setCrossFilter(null)}
                      filter={widgetFilter}
                      widgetControls={widgetControls}
                      onChangeChart={onUpdateWidget ? (nextChart => onUpdateWidget(widget.id, { chart: nextChart })) : undefined}
                      compact={widget.col_span !== 2}
                      cardId={widget.id}
                      dashboardId={dashboardId}
                      versionKey={versionKey}
                    />
                  )}
                </div>
              );
            })}
            {addingWidget && (
              <div className="widget-cell span-1">
                <div className="panel widget-loading-card" role="status" aria-live="polite">
                  <AnimatedIcon name="loading" size={20} loop autoplay />
                  <span>Đang thêm biểu đồ mới…</span>
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    );
  }

  return wrapWithUpdating(
    <div className="dashboard-stack">
      <SingleDashboardBlock
        key={`primary:${versionKey ?? ""}`}
        output={output}
        metric={metric}
        activeCrossFilter={crossFilter}
        onSelectLabel={handleSelectLabel}
        onClearCrossFilter={() => setCrossFilter(null)}
        onChangeChart={onChangePrimaryChart}
        filter={filter}
        cardId="primary"
        dashboardId={dashboardId}
        versionKey={versionKey}
      />
      {addingWidget && (
        <div className="widget-grid">
          <div className="widget-cell span-1">
            <div className="panel widget-loading-card" role="status" aria-live="polite">
              <AnimatedIcon name="loading" size={20} loop autoplay />
              <span>Đang thêm biểu đồ mới…</span>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
