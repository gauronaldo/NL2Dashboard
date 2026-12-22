import { expect, test } from "vitest";
import { buildSnapshotHtml } from "./snapshot";
import type { Output } from "./types";

test("export escapes dynamic text and contains only scoped server result", () => {
  const output: Output = {
    ok: true, elapsed_ms: 1, trace: [],
    plan: { metric: "booking_value", region: "Miền Bắc", quarter: "Q2", chart: "bar", title: "<script>alert(1)</script>", variant: "baseline" },
    result: { total: 1500, unit: "triệu VND", by_region: [{ label: "Miền Bắc", value: 1500 }], by_quarter: [{ label: "Q2", value: 1500 }], insight: "Miền Bắc đóng góp 1500", source: "CSV" },
  };
  const html = buildSnapshotHtml(output);
  expect(html).toContain("&lt;script&gt;");
  expect(html).not.toContain("<script>");
  expect(html).not.toContain("Miền Nam");
  expect(html).toContain("Miền Bắc");
  expect(html).toContain('class="bars"');
  expect(html).toContain("In / Lưu PDF");
});

test("export includes the applied custom dimension and excludes other groups", () => {
  const output: Output = {
    ok: true, elapsed_ms: 1, trace: [],
    plan: { metric: "sales", region: "Miền Bắc", quarter: null, chart: "bar", title: "Bán hàng", variant: "baseline" },
    result: { total: 120, unit: "đồng", by_region: [], by_quarter: [], insight: "Tổng bán 120", source: "Nguồn thử", dimension_label: "Nhóm", dimension_value: "A", series: [{ label: "A", value: 120 }] },
  };
  const html = buildSnapshotHtml(output);
  expect(html).toContain("Nhóm: A");
  expect(html).toContain("120");
  expect(html).not.toContain("Miền Nam");
  expect(html).not.toContain("<h3>Theo quý</h3>");
});

test("export preserves the approved line chart offline", () => {
  const output: Output = {
    ok: true, elapsed_ms: 1, trace: [],
    plan: { metric: "sales", region: null, quarter: null, chart: "line", title: "Bán hàng", variant: "baseline" },
    result: { total: 4, unit: "đồng", by_region: [], by_quarter: [{ label: "Q1", value: -1 }, { label: "Q2", value: 5 }], insight: "", source: "Nguồn thử" },
  };
  const html = buildSnapshotHtml(output);
  expect(html).toContain('<polyline points="20,180 580,20"');
  expect(html).toContain('aria-label="Theo quý: biểu đồ đường"');
  expect(html).not.toContain('class="bars"');
  expect(html).not.toMatch(/<script|<link|https?:\/\//i);
});

test("export preserves the real_estate_v2 time scope", () => {
  const output: Output = {
    ok: true, elapsed_ms: 1, trace: [],
    plan: { metric: "avg_ppsqm", region: "Miền Trung", quarter: "Q3", chart: "bar", title: "Đơn giá/m²", variant: "baseline" },
    result: { total: 97.5, unit: "triệu/m²", by_region: [], by_quarter: [], insight: "", source: "real_estate_v2", time_scope: "Q3/2025" },
  };
  expect(buildSnapshotHtml(output)).toContain("Q3/2025");
});

test("export renders multiple pinned widgets into one frozen artifact", () => {
  const output: Output = {
    ok: true, elapsed_ms: 1, trace: [],
    plan: { metric: "collected_cash", region: "Miền Bắc", quarter: "Q2", chart: "bar", title: "Tổng hợp", variant: "baseline" },
    result: { total: 1300, unit: "triệu VND", by_region: [], by_quarter: [{ label: "Q2", value: 1300 }], insight: "Thu 1300", source: "PostgreSQL" },
  };
  const html = buildSnapshotHtml(output, [
    { id: "w1", title: "Widget 1 - Tiền thu", col_span: 1, output },
    { id: "w2", title: "Widget 2 - Giao dịch", col_span: 2, output: { ...output, result: { ...output.result!, total: 42, unit: "giao dịch", insight: "42 giao dịch" } } },
  ]);
  expect(html).toContain("Widget 1 - Tiền thu");
  expect(html).toContain("Widget 2 - Giao dịch");
  expect(html).toContain("1.300 triệu VND");
  expect(html).toContain("42 giao dịch");
});

test("export marks unapproved draft snapshots clearly", () => {
  const output: Output = {
    ok: true, elapsed_ms: 1, trace: [],
    plan: { metric: "avg_ppsqm", region: "Miền Bắc", quarter: "Q4", chart: "bar", title: "Đơn giá", variant: "baseline" },
    result: { total: 146.3, unit: "triệu/m²", by_region: [], by_quarter: [], insight: "", source: "real_estate_v2" },
  };
  const html = buildSnapshotHtml(output, undefined, { approved: false });
  expect(html).toContain("bản nháp (chưa duyệt)");
  expect(html).not.toContain("bản đã duyệt");
});

test("export renders donut SVG and table mode cleanly", () => {
  const output: Output = {
    ok: true, elapsed_ms: 1, trace: [],
    plan: { metric: "listing_count", region: null, quarter: null, chart: "donut", title: "Cơ cấu", variant: "baseline" },
    result: { total: 30, unit: "tin", by_region: [], by_quarter: [], series: [{ label: "Bắc", value: 20 }, { label: "Nam", value: 10 }], insight: "", source: "PG" },
  };
  const donutHtml = buildSnapshotHtml(output);
  expect(donutHtml).toContain("biểu đồ vành khuyên");
  const tableHtml = buildSnapshotHtml({ ...output, plan: { ...output.plan!, chart: "table" } });
  expect(tableHtml).not.toContain('class="bars"');
  expect(tableHtml).toContain("<th>Bắc</th><td>20</td>");
});
