import type { DashboardWidget, Output } from "./types";

export function sanitizeFilename(title: string, fallback = "dashboard"): string {
  const cleaned = String(title || "")
    .trim()
    .toLowerCase()
    .replace(/[/\\:*?"<>|\s]+/g, "-")
    .replace(/-+/g, "-")
    .replace(/^-|-$/g, "");
  return cleaned || fallback;
}

export function csvCell(val: unknown): string {
  const text = String(val ?? "");
  const safe = /^[=+\-@\t\r]/.test(text) ? `'${text}` : text;
  return `"${safe.replace(/"/g, '""')}"`;
}

export function buildDashboardCsv(output: Output, widgets?: DashboardWidget[]): string {
  const validWidgets = (widgets || []).filter(w => !w.filter_note && w.output?.result);
  if (validWidgets.length > 0) {
    const lines = [
      [csvCell("Widget"), csvCell("Nhóm / Chiều"), csvCell("Giá trị"), csvCell("Đơn vị")].join(","),
    ];
    for (const widget of validWidgets) {
      const res = widget.output.result!;
      const rows = res.series?.length
        ? res.series
        : res.by_quarter?.length
          ? res.by_quarter
          : res.by_region?.length
            ? res.by_region
            : [{ label: "Tổng hợp", value: res.total }];
      for (const row of rows) {
        lines.push([
          csvCell(widget.title),
          csvCell(row.label),
          csvCell(row.value),
          csvCell(res.unit || ""),
        ].join(","));
      }
    }
    return lines.join("\n");
  }

  const res = output.result;
  const rows = res?.series?.length
    ? res.series
    : res?.by_quarter?.length
      ? res.by_quarter
      : res?.by_region?.length
        ? res.by_region
        : res
          ? [{ label: "Tổng hợp", value: res.total }]
          : [];
  const lines = [
    [csvCell("Nhóm"), csvCell(`Giá trị (${res?.unit || ""})`)].join(","),
    ...rows.map(r => [csvCell(r.label), csvCell(r.value)].join(",")),
  ];
  return lines.join("\n");
}
