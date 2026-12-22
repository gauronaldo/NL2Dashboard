"use client";

import { useState } from "react";
import type { DashboardWidget, Trace } from "@/lib/types";

export function TracePanel({ trace, sql, widgets }: { trace: Trace[]; sql?: string; widgets?: DashboardWidget[] }) {
  const [copiedSql, setCopiedSql] = useState(false);
  const [selectedId, setSelectedId] = useState<string>("primary");
  const activeWidget = widgets?.find(w => w.id === selectedId);
  const activeTrace = activeWidget ? activeWidget.output.trace : trace;
  const activeSql = activeWidget ? activeWidget.output.sql : sql;
  const executed = activeTrace.some(step => step.detail.executed === true);

  return (
    <section className="panel trace-panel">
      <div className="trace-heading">
        <div>
          <h3>Quá trình xử lý</h3>
          <p className="hint">Mỗi bước cho biết điều gì được chọn hoặc chặn trước khi truy vấn.</p>
        </div>
        <div className="row wrap">
          {widgets && widgets.length > 0 && (
            <select
              aria-label="Chọn widget để xem SQL & Trace"
              className="compact-chart-select"
              value={activeWidget ? activeWidget.id : "primary"}
              onChange={e => {
                setSelectedId(e.target.value);
                setCopiedSql(false);
              }}
            >
              <option value="primary">Biểu đồ chính</option>
              {widgets.map(w => (
                <option key={w.id} value={w.id}>{w.title}</option>
              ))}
            </select>
          )}
          <span>{activeTrace.length} bước</span>
        </div>
      </div>

      {activeTrace.length > 0 && (
        <div className="trace-pipeline" aria-label="Chuỗi kiểm tra truy vấn">
          {activeTrace.map((t, i) => (
            <span key={`${t.stage}-pill-${i}`} className={`trace-step-pill ${t.decision === "blocked" ? "blocked" : ""}`}>
              <span>{t.decision === "blocked" ? "✕" : "✓"}</span>
              <span>{t.stage}</span>
              <small className="tabular">{t.elapsed_ms}ms</small>
            </span>
          ))}
        </div>
      )}

      <ol className="trace">
        {activeTrace.map((t, i) => (
          <li key={`${t.stage}-${i}`} className={t.decision === "blocked" ? "blocked" : ""}>
            <details>
              <summary>
                <strong>{t.stage}</strong>
                <span>
                  {t.decision === "blocked" ? `Bị chặn · ${t.code}` : "Đạt"} · {t.elapsed_ms} ms
                </span>
              </summary>
              <pre>{JSON.stringify(t.detail, null, 2)}</pre>
            </details>
          </li>
        ))}
      </ol>

      {activeSql && (
        <details className="trace-sql">
          <summary>{executed ? "SQL đã thực thi trên PostgreSQL" : "SQL dùng để kiểm tra"}</summary>
          <div className="sql-copy-bar">
            <button
              type="button"
              className="secondary compact-btn"
              onClick={() => {
                void navigator.clipboard?.writeText(activeSql);
                setCopiedSql(true);
                setTimeout(() => setCopiedSql(false), 1800);
              }}
            >
              {copiedSql ? "Đã sao chép SQL" : "Sao chép SQL"}
            </button>
          </div>
          <pre className="sql">{activeSql}</pre>
        </details>
      )}
    </section>
  );
}
