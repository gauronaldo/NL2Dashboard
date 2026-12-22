import type { DashboardWidget, Output } from "./types";

export function escapeHtml(value: unknown) {
  return String(value ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c] || c);
}

const PIE_COLORS = ["#2f6aac", "#c96a1c", "#3d8a6a", "#8a6bb8", "#b8a03d", "#7a7a72"];

function renderPieSvg(title: string, values: { label: string; value: number }[], donut: boolean): string {
  const positives = values.filter(item => item.value > 0);
  const sum = positives.reduce((acc, item) => acc + item.value, 0);
  if (!positives.length || sum <= 0) return "";
  let angle = -Math.PI / 2;
  const cx = 110;
  const cy = 110;
  const r = 90;
  const ir = donut ? 48 : 0;
  const paths = positives.map((item, idx) => {
    const slice = (item.value / sum) * Math.PI * 2;
    const end = angle + slice;
    const large = slice > Math.PI ? 1 : 0;
    const x1 = cx + r * Math.cos(angle);
    const y1 = cy + r * Math.sin(angle);
    const x2 = cx + r * Math.cos(end);
    const y2 = cy + r * Math.sin(end);
    const fill = PIE_COLORS[idx % PIE_COLORS.length];
    let d: string;
    if (positives.length === 1) {
      d = donut
        ? `M ${cx} ${cy - r} A ${r} ${r} 0 1 1 ${cx - 0.01} ${cy - r} L ${cx - 0.01} ${cy - ir} A ${ir} ${ir} 0 1 0 ${cx} ${cy - ir} Z`
        : `M ${cx} ${cy - r} A ${r} ${r} 0 1 1 ${cx - 0.01} ${cy - r} Z`;
    } else if (donut) {
      const ix1 = cx + ir * Math.cos(end);
      const iy1 = cy + ir * Math.sin(end);
      const ix2 = cx + ir * Math.cos(angle);
      const iy2 = cy + ir * Math.sin(angle);
      d = `M ${x1.toFixed(2)} ${y1.toFixed(2)} A ${r} ${r} 0 ${large} 1 ${x2.toFixed(2)} ${y2.toFixed(2)} L ${ix1.toFixed(2)} ${iy1.toFixed(2)} A ${ir} ${ir} 0 ${large} 0 ${ix2.toFixed(2)} ${iy2.toFixed(2)} Z`;
    } else {
      d = `M ${cx} ${cy} L ${x1.toFixed(2)} ${y1.toFixed(2)} A ${r} ${r} 0 ${large} 1 ${x2.toFixed(2)} ${y2.toFixed(2)} Z`;
    }
    angle = end;
    return `<path d="${d}" fill="${fill}" stroke="#fff" stroke-width="1.5"/>`;
  }).join("");
  const legend = positives.map((item, idx) => {
    const pct = ((item.value / sum) * 100).toLocaleString("vi-VN", { maximumFractionDigits: 1 });
    return `<li><i style="background:${PIE_COLORS[idx % PIE_COLORS.length]}"></i><span>${escapeHtml(item.label)}</span><strong>${escapeHtml(item.value.toLocaleString("vi-VN"))} (${pct}%)</strong></li>`;
  }).join("");
  return `<div class="pie-wrap"><svg role="img" aria-label="${escapeHtml(title)}: ${donut ? "biểu đồ vành khuyên" : "biểu đồ tròn"}" viewBox="0 0 220 220" width="200" height="200">${paths}</svg><ul class="pie-legend">${legend}</ul></div>`;
}

function renderOutputBlock(output: Output, blockTitle?: string, approved = true): string {
  if (!output.result || !output.plan) return "";
  const result = output.result;
  const chartKind = output.plan.chart;
  const rows = (values: { label: string; value: number }[]) => values.map(x => `<tr><th>${escapeHtml(x.label)}</th><td>${escapeHtml(x.value)}</td></tr>`).join("");
  const section = (title: string, values: { label: string; value: number }[]) => {
    if (!values.length) return "";
    if (chartKind === "kpi_card") {
      return `<section><h3>${escapeHtml(title)}</h3><table>${rows(values)}</table></section>`;
    }
    if (chartKind === "table") {
      return `<section><h3>${escapeHtml(title)}</h3><table>${rows(values)}</table></section>`;
    }
    const ordered = chartKind === "funnel" || chartKind === "treemap"
      ? [...values].sort((a, b) => b.value - a.value)
      : values;
    const maximum = Math.max(...ordered.map(item => Math.abs(item.value)), 1);
    const bars = ordered.map(item => `<li><span>${escapeHtml(item.label)}</span><div class="bar"><i style="width:${Math.abs(item.value) / maximum * 100}%;background:${item.value < 0 ? "#9e3325" : "#1767c8"}"></i></div><strong>${escapeHtml(item.value.toLocaleString("vi-VN"))}</strong></li>`).join("");
    const min = Math.min(0, ...ordered.map(item => item.value));
    const max = Math.max(0, ...ordered.map(item => item.value));
    const span = max - min || 1;
    const points = ordered.map((item, index) => `${ordered.length === 1 ? 300 : 20 + index * 560 / (ordered.length - 1)},${180 - (item.value - min) * 160 / span}`).join(" ");
    let chart: string;
    if (chartKind === "line" || chartKind === "area") {
      const areaFill = chartKind === "area" ? `<polygon points="20,180 ${points} 580,180" fill="#1767c8" fill-opacity="0.14"/>` : "";
      chart = `<svg role="img" aria-label="${escapeHtml(title)}: biểu đồ đường" viewBox="0 0 600 200" style="width:100%;height:auto">${areaFill}<polyline points="${points}" fill="none" stroke="#1767c8" stroke-width="3"/><g fill="#1767c8">${points.split(" ").map(point => { const [x, y] = point.split(","); return `<circle cx="${x}" cy="${y}" r="4"/>`; }).join("")}</g></svg>`;
    } else if (chartKind === "pie" || chartKind === "donut") {
      chart = renderPieSvg(title, ordered, chartKind === "donut") || `<ul class="bars">${bars}</ul>`;
    } else {
      chart = `<ul class="bars">${bars}</ul>`;
    }
    return `<section><h3>${escapeHtml(title)}</h3>${chart}<table>${rows(ordered)}</table></section>`;
  };
  const statusLabel = approved ? "bản đã duyệt" : "bản nháp (chưa duyệt)";
  return `<div class="widget-block">${blockTitle ? `<h2 class="widget-title">${escapeHtml(blockTitle)}</h2>` : ""}<p>${escapeHtml(output.plan.region || "Toàn quốc")} · ${escapeHtml(result.time_scope || output.plan.quarter || "Toàn bộ thời gian dữ liệu")}${result.dimension_value != null ? ` · ${escapeHtml(result.dimension_label)}: ${escapeHtml(result.dimension_value)}` : ""} · ${statusLabel}</p><h2>${escapeHtml(result.total.toLocaleString("vi-VN"))} ${escapeHtml(result.unit)}</h2><p>${escapeHtml(result.insight)}</p>${section("Theo quý", result.by_quarter)}${section("Theo khu vực", result.by_region)}${section(result.dimension_label || "Phân tích", result.series || [])}<p><small>${escapeHtml(result.source)} · ảnh chụp dữ liệu khi xuất</small></p></div>`;
}

export function buildSnapshotHtml(output: Output, widgets?: DashboardWidget[], options?: { approved?: boolean }): string {
  const approved = options?.approved ?? true;
  const validWidgets = (widgets || []).filter(w => w.output?.result && w.output?.plan);
  if (!validWidgets.length && (!output.result || !output.plan)) throw new Error("Chưa có dashboard để xuất.");
  const title = validWidgets.length ? (output.plan?.title || validWidgets[0].title) : output.plan!.title;
  const body = validWidgets.length > 1
    ? validWidgets.map(w => renderOutputBlock(w.output, w.title, approved)).join("")
    : renderOutputBlock(validWidgets[0]?.output || output, undefined, approved);
  return `<!doctype html><html lang="vi"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>${escapeHtml(title)}</title><style>*{box-sizing:border-box}html{overflow-wrap:anywhere}:root{color:#1c2d42;background:#f4f7fb}button{background:#1767c8;color:white;border:0;border-radius:999px;padding:10px 16px;font:inherit;cursor:pointer}button:focus-visible{outline:3px solid #1767c8;outline-offset:3px}body{font:16px "Segoe UI",Arial,sans-serif;max-width:980px;margin:40px auto;padding:28px;color:#1c2d42;background:#fff;border:1px solid #dce5f0;border-radius:18px}h1{font-size:30px;letter-spacing:-.04em;margin:0 0 8px}h2{display:inline-block;margin:18px 0 8px;padding:18px 22px;background:#1767c8;color:#fff;border-radius:14px;font-size:30px}h2.widget-title{display:block;background:transparent;color:#1c2d42;padding:0;font-size:22px;margin:24px 0 6px}section{margin-top:22px;padding:20px;background:#fff;border:1px solid #dce5f0;border-radius:14px}section h3{margin:0 0 16px}table{border-collapse:collapse;width:100%;margin-top:14px}td,th{padding:10px;border-bottom:1px solid #dce5f0;text-align:left}small{color:#5e7088}.bars{list-style:none;padding:0}.bars li{display:grid;grid-template-columns:minmax(80px,1fr) 3fr auto;gap:12px;align-items:center;margin:10px 0}.bar{background:#e8f0fb;height:12px;border-radius:999px;overflow:hidden}.bar i{display:block;height:100%;background:#1767c8}.pie-wrap{display:flex;gap:20px;align-items:center;flex-wrap:wrap}.pie-legend{list-style:none;padding:0;margin:0;flex:1;min-width:200px}.pie-legend li{display:flex;align-items:center;gap:8px;margin:6px 0}.pie-legend i{width:10px;height:10px;border-radius:50%;display:inline-block}.pie-legend strong{margin-left:auto}.widget-block+.widget-block{border-top:2px solid #dce5f0;margin-top:28px;padding-top:16px}@media(max-width:560px){body{margin:16px auto;padding:18px}section{padding:14px}h1{font-size:26px}h2{font-size:26px}.bars li{grid-template-columns:minmax(0,1fr) 2fr auto;gap:8px}}@media print{:root,body{background:#fff}body{margin:0;border:0;border-radius:0;padding:0;max-width:none}button{display:none}}</style><h1>${escapeHtml(title)}</h1>${body}<button onclick="print()">In / Lưu PDF</button></html>`;
}
