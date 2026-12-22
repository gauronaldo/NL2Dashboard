import { expect, test } from "vitest";
import { buildDashboardCsv, csvCell, sanitizeFilename } from "./csv";
import type { DashboardWidget, Output } from "./types";

test("sanitizeFilename strips slashes and unsafe characters", () => {
  expect(sanitizeFilename("Đơn giá/m² Q4")).toBe("đơn-giá-m²-q4");
  expect(sanitizeFilename("///")).toBe("dashboard");
});

test("csvCell neutralizes formula injection", () => {
  expect(csvCell("=CMD()")).toBe("\"'=CMD()\"");
  expect(csvCell("+1+1")).toBe("\"'+1+1\"");
  expect(csvCell("-10")).toBe("\"'-10\"");
  expect(csvCell("@SUM")).toBe("\"'@SUM\"");
});

test("buildDashboardCsv exports all pinned widgets and falls back to total", () => {
  const output: Output = {
    ok: true,
    elapsed_ms: 1,
    trace: [],
    plan: { metric: "m1", region: null, quarter: null, chart: "kpi_card", title: "K", variant: "baseline" },
    result: { total: 99, unit: "tin", by_region: [], by_quarter: [], insight: "", source: "PG" },
  };
  expect(buildDashboardCsv(output)).toContain('"Tổng hợp","99"');

  const widgets: DashboardWidget[] = [
    { id: "w1", title: "W1", col_span: 1, output: { ...output, result: { ...output.result!, series: [{ label: "=bad", value: 10 }] } } },
    { id: "w2", title: "W2", col_span: 1, output: { ...output, result: { ...output.result!, unit: "tỷ", series: [{ label: "Hà Nội", value: 25 }] } } },
  ];
  const csv = buildDashboardCsv(output, widgets);
  expect(csv).toContain('"W1","\'=bad","10","tin"');
  expect(csv).toContain('"W2","Hà Nội","25","tỷ"');
});
