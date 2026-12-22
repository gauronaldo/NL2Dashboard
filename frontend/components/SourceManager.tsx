"use client";

import { useEffect, useRef, useState } from "react";
import { AnimatedIcon } from "@/components/AnimatedIcon";
import { workspaceRequest } from "@/lib/workspace";

type Source = { id: string; name: string; schema_name: string; can_create: boolean };
type Column = { source: { table: string; column: string }; label: string; semantic_type: string; hidden: boolean; note: string };
type Metric = { id: string; label: string; unit: string; aggregation: string; column: { table: string; column: string }; denominator?: { table: string; column: string } | null; scale?: number; dimensions: { table: string; column: string }[]; filters?: { column: { table: string; column: string }; value: string }[] };
type RegionMapping = { column: { table: string; column: string }; values: Record<string, string[]> };
type Model = { columns: Column[]; metrics: Metric[]; relationships: { source: { table: string; column: string }; target: { table: string; column: string } }[]; region_mapping: RegionMapping | null };
type Semantic = { model: Model; revision: number; confirmed_version: number | null; requires_revalidation: boolean; metadata: { tables: Record<string, { column_name: string; data_type: string }[]> } };

const REGION_PAGE_SIZE = 3;

function getPageItems(current: number, total: number): (number | "ellipsis")[] {
  if (total <= 7) {
    return Array.from({ length: total }, (_, idx) => idx + 1);
  }
  const pages = new Set<number>([1, total, current - 1, current, current + 1]);
  const sorted = Array.from(pages)
    .filter(p => p >= 1 && p <= total)
    .sort((a, b) => a - b);
  const items: (number | "ellipsis")[] = [];
  for (let i = 0; i < sorted.length; i++) {
    if (i > 0 && sorted[i] - sorted[i - 1] > 1) {
      items.push("ellipsis");
    }
    items.push(sorted[i]);
  }
  return items;
}

export function SourceManager({ projectId, initialSourceId = "", mode = "source", onSourceChange, onConfirmed }: { projectId: string; initialSourceId?: string; mode?: "source" | "semantic"; onSourceChange: (sourceId: string) => void; onConfirmed: (sourceId: string) => Promise<void> }) {
  const base = `/projects/${projectId}/sources`;
  const [sources, setSources] = useState<Source[]>([]);
  const [selected, setSelected] = useState("");
  const selectedRef = useRef("");
  const loadEpoch = useRef(0);
  const [state, setState] = useState<Semantic | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [metric, setMetric] = useState({ id: "", label: "", unit: "", aggregation: "sum", column: "", denominator: "", scale: "1", dimension: "" });
  const [editingMetricId, setEditingMetricId] = useState<string | null>(null);
  const [metricFilter, setMetricFilter] = useState({ column: "", value: "" });
  const [preview, setPreview] = useState<{ metricLabel: string; value: number | null; unit: string; sql: string; tables: string[] } | null>(null);
  const [regionColumn, setRegionColumn] = useState("");
  const [regionRows, setRegionRows] = useState<{ name: string; values: string }[]>([]);
  const [schemaText, setSchemaText] = useState("");
  const [schemaReply, setSchemaReply] = useState<string[]>([]);
  const [sourceNotice, setSourceNotice] = useState("");
  const [showConnect, setShowConnect] = useState(false);
  const [editing, setEditing] = useState(false);
  const [schemaSearch, setSchemaSearch] = useState("");
  const [formTab, setFormTab] = useState<"kpi" | "region">("kpi");
  const [formNotice, setFormNotice] = useState("");
  const [regionPage, setRegionPage] = useState(1);

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError("");
    try { await action(); } catch (err) { setError((err as Error).message); } finally { setBusy(false); }
  }
  async function refreshSources() { setSources(await workspaceRequest<Source[]>(base)); }
  function chooseSource(id: string) { selectedRef.current = id; loadEpoch.current++; setSelected(id); setFormNotice(""); }
  async function load(id: string) {
    if (selectedRef.current !== id) return;
    const epoch = ++loadEpoch.current;
    const loaded = await workspaceRequest<Semantic>(`${base}/${id}/semantic`);
    if (selectedRef.current !== id || loadEpoch.current !== epoch) return;
    setState(loaded);
    setEditingMetricId(null);
    setMetric({ id: "", label: "", unit: "", aggregation: "sum", column: "", denominator: "", scale: "1", dimension: "" });
    setMetricFilter({ column: "", value: "" });
    setShowConnect(false);
    setSourceNotice(loaded.requires_revalidation ? "Schema nguồn đã thay đổi. Hãy xem lại và xác nhận trước khi chỉnh dashboard." : "");
    const mapping = loaded.model.region_mapping;
    const index = mapping ? loaded.model.columns.findIndex(column => column.source.table === mapping.column.table && column.source.column === mapping.column.column) : -1;
    setRegionColumn(index < 0 ? "" : String(index));
    setRegionRows(
      mapping
        ? Object.entries(mapping.values).map(([name, vals]) => ({ name, values: vals.join(", ") }))
        : []
    );
    setRegionPage(1);
  }
  useEffect(() => {
    let active = true;
    workspaceRequest<Source[]>(base).then(async data => {
      if (!active) return;
      setSources(data);
      const targetId = initialSourceId && data.some(item => item.id === initialSourceId && item.can_create)
        ? initialSourceId
        : (data.find(item => item.can_create)?.id || "");
      if (targetId) {
        chooseSource(targetId);
        const result = await workspaceRequest<{ changed: boolean }>(`${base}/${targetId}/reconnect`, "POST");
        if (active && selectedRef.current === targetId && result.changed) setSourceNotice("Schema nguồn có cột mới. Hãy xem lại và xác nhận trước khi chỉnh dashboard.");
        if (active) await load(targetId);
      }
    }).catch(err => { if (active) setError(err.message); });
    return () => { active = false; loadEpoch.current++; };
  }, [base, initialSourceId]);

  return <>
    <header className="source-page-intro">
      <h2>{mode === "source" ? "Nguồn dữ liệu" : "Schema và định nghĩa chỉ số"}</h2>
      <p className="hint flush">Chọn nguồn dữ liệu, kiểm tra schema, chỉ số và ánh xạ vùng, sau đó bấm <strong>Xác nhận schema</strong> để dùng cho dashboard.</p>
    </header>
    {error && (
      <p className="error row" role="alert">
        <AnimatedIcon name="alert" size={16} autoplay />
        <span>{error}</span>
      </p>
    )}
    {(!state || showConnect) && (
      <div className="source-connect-layout">
        <div className="panel source-sample-panel">
          <div>
            <h2>Dữ liệu mẫu có sẵn</h2>
            <p className="hint flush-top">Nguồn PostgreSQL chỉ đọc, đã có sẵn bảng, quan hệ và chỉ số.</p>
          </div>
          <div className="source-sample-card">
            <div className="row between">
              <strong>Bất động sản Việt Nam (v2)</strong>
              <span className="version-badge">Khuyên dùng</span>
            </div>
            <p className="hint flush">6 bảng chuẩn hóa · 63 tỉnh thành · dữ liệu 06/2025 – 12/2025 · có sẵn chỉ số &amp; ánh xạ vùng.</p>
            <button className="cta-btn row" disabled={busy} onClick={() => void run(async () => {
              const source = await workspaceRequest<{ id: string }>(`${base}/real_estate_v2`, "POST");
              await refreshSources(); chooseSource(source.id); onSourceChange(source.id); setPreview(null); setSchemaReply([]); setSourceNotice(""); await load(source.id);
            })}>
              {busy && <AnimatedIcon name="loading" size={14} loop autoplay />}
              <span>Dùng dữ liệu BĐS Việt Nam</span>
            </button>
          </div>
        </div>
        <form className="panel auth-form connect-form" onSubmit={event => {
          event.preventDefault();
          const form = new FormData(event.currentTarget);
          void run(async () => {
            const source = await workspaceRequest<{ id: string }>(base, "POST", {
              name: form.get("name"), host: form.get("host"), port: Number(form.get("port")), database: form.get("database"),
              username: form.get("username"), password: form.get("password"), schema_name: form.get("schema_name"), sslmode: form.get("sslmode"),
            });
            await refreshSources();
            chooseSource(source.id);
            onSourceChange(source.id);
            await load(source.id);
          });
        }}>
          <h2>Kết nối PostgreSQL</h2>
          <label>Tên nguồn<input name="name" required /></label>
          <label>Host<input name="host" required /></label>
          <label>Port<input name="port" type="number" min="1" max="65535" defaultValue="5432" required /></label>
          <label>Database<input name="database" required /></label>
          <label>Schema<input name="schema_name" defaultValue="public" required /></label>
          <label>Tài khoản chỉ đọc<input name="username" required autoComplete="off" /></label>
          <label>Mật khẩu<input name="password" type="password" autoComplete="new-password" /></label>
          <label>TLS<select name="sslmode" defaultValue="require"><option value="require">Bắt buộc</option><option value="verify-full">Xác minh chứng chỉ và hostname</option><option value="verify-ca">Xác minh chứng chỉ</option><option value="disable">Tắt TLS</option></select></label>
          <button className="row" disabled={busy}>
            {busy && <AnimatedIcon name="loading" size={14} loop autoplay />}
            <span>Kết nối</span>
          </button>
        </form>
      </div>
    )}
    <div className="panel source-selector-bar">
      <label className="source-selector-field">Nguồn đã kết nối<select disabled={busy} value={selected} onChange={event => {
        const id = event.target.value;
        chooseSource(id);
        onSourceChange(id);
        setState(null);
        setPreview(null);
        setSchemaReply([]);
        setSourceNotice("");
        if (id) void run(async () => {
          const result = await workspaceRequest<{ changed: boolean }>(`${base}/${id}/reconnect`, "POST");
          if (selectedRef.current === id && result.changed) setSourceNotice("Schema nguồn có cột mới. Hãy xem lại và xác nhận trước khi chỉnh dashboard.");
          await load(id);
        });
      }}><option value="">Chọn nguồn</option>{sources.filter(source => source.can_create).map(source => <option key={source.id} value={source.id}>{source.name} · {source.schema_name}</option>)}</select></label>
      {(selected || state) && (
        <div className="row source-actions">
          {selected && (
            <button type="button" className="secondary row" disabled={busy} onClick={() => void run(async () => {
              const result = await workspaceRequest<{ changed: boolean }>(`${base}/${selected}/reconnect`, "POST");
              if (selectedRef.current === selected && result.changed) setSourceNotice("Schema nguồn có cột mới. Hãy xem lại và xác nhận trước khi chỉnh dashboard.");
              await load(selected);
            })}>
              <AnimatedIcon name="refresh" size={15} autoplay={busy} loop={busy} />
              <span>Làm mới schema</span>
            </button>
          )}
          {selected && <button type="button" className="secondary" disabled={busy} onClick={() => {
            if (!window.confirm("Ngắt kết nối nguồn trong màn hình này? Schema và các cuộc trò chuyện của nguồn được giữ lại.")) return;
            chooseSource(""); onSourceChange(""); setState(null); setPreview(null); setSchemaReply([]);
          }}>Ngắt kết nối</button>}
          {selected && <button type="button" className="secondary danger-btn row" disabled={busy} onClick={() => {
            if (!window.confirm("Xóa vĩnh viễn nguồn dữ liệu và cấu hình semantic này? (Chỉ xóa được khi không còn dashboard nào sử dụng.)")) return;
            void run(async () => {
              await workspaceRequest(`${base}/${selected}`, "DELETE");
              await refreshSources();
              chooseSource("");
              onSourceChange("");
              setState(null);
              setPreview(null);
              setSchemaReply([]);
              setSourceNotice("Đã xóa nguồn dữ liệu.");
            });
          }}>
            <AnimatedIcon name="trash" size={14} />
            <span>Xóa nguồn</span>
          </button>}
          {state && <button type="button" className="secondary" onClick={() => setShowConnect(!showConnect)}>{showConnect ? "Ẩn kết nối khác" : "Kết nối nguồn khác"}</button>}
        </div>
      )}
    </div>
    {state && <section className="panel source-schema-panel">
      <div className="row between schema-head">
        <div>
          <h2>Schema nguồn</h2>
          <span className={state.confirmed_version ? "published-status row" : "draft-status"}>
            {state.confirmed_version && <AnimatedIcon name="checkmark" size={14} autoplay />}
            <span>Bản nháp {state.revision} · {state.confirmed_version ? `Đã xác nhận v${state.confirmed_version}` : "Chưa xác nhận"}</span>
          </span>
        </div>
        <div className="row">
          <button
            type="button"
            className="cta-btn row"
            disabled={busy || !state.model.metrics.length}
            onClick={() => void run(async () => {
              await workspaceRequest(`${base}/${selected}/semantic/confirm`, "POST", { revision: state.revision });
              await load(selected);
              setSourceNotice("");
              await onConfirmed(selected);
            })}
          >
            {busy && <AnimatedIcon name="loading" size={14} loop autoplay />}
            <span>Xác nhận schema</span>
          </button>
          <button type="button" className="secondary" aria-expanded={editing} onClick={() => setEditing(!editing)}>
            {editing ? "Đóng chat schema" : "Chỉnh sửa qua chat"}
          </button>
        </div>
      </div>
      {sourceNotice && <p role="status">{sourceNotice}</p>}
      <div className="members-summary" aria-label="Tổng quan schema">
        <div className="members-stat">
          <strong>{Object.keys(state.metadata.tables).length}</strong>
          <span>Bảng dữ liệu</span>
        </div>
        <div className="members-stat">
          <strong>{state.model.columns.length}</strong>
          <span>Cột trong model</span>
        </div>
        <div className="members-stat">
          <strong>{state.model.metrics.length}</strong>
          <span>Chỉ số đã định nghĩa</span>
        </div>
        <div className="members-stat">
          <strong>{state.model.relationships.length}</strong>
          <span>Quan hệ</span>
        </div>
      </div>
      <div className={`schema-workspace ${editing ? "with-editor" : ""}`}><div className="schema-content">
      <div className="source-schema-grid">
      <div className="source-schema-main">
      <details><summary>Các cột trong nguồn PostgreSQL</summary>{Object.entries(state.metadata.tables).map(([table, columns]) => <p key={table}><strong>{table}</strong> · {columns.map(column => `${column.column_name} (${column.data_type})`).join(", ")}</p>)}</details>
      <input
        type="search"
        aria-label="Tìm cột trong schema"
        placeholder="Tìm bảng hoặc cột…"
        value={schemaSearch}
        onChange={e => setSchemaSearch(e.target.value)}
      />
      <div className="schema-grid">{Array.from(new Set(state.model.columns.map(column => column.source.table))).map(table => {
        const needle = schemaSearch.trim().toLowerCase();
        const cols = state.model.columns.filter(column => column.source.table === table && (!needle || table.toLowerCase().includes(needle) || column.source.column.toLowerCase().includes(needle) || column.label.toLowerCase().includes(needle)));
        if (!cols.length) return null;
        return <div className="schema-table" key={table}>
          <h3>{table}</h3>{cols.map(column => <div key={column.source.column}>{column.label} ({column.source.column}) · {column.semantic_type}{column.hidden ? " · Đã ẩn" : ""}{column.note && <small> · {column.note}</small>}</div>)}
        </div>;
      })}</div>
      <h3>Quan hệ đã chọn</h3>{state.model.relationships.length ? <ul className="relation-list">{state.model.relationships.map(relation => <li key={`${relation.source.table}.${relation.source.column}-${relation.target.table}.${relation.target.column}`}>{relation.source.table}.{relation.source.column} → {relation.target.table}.{relation.target.column}</li>)}</ul> : <p className="hint flush">Chưa có quan hệ.</p>}
      <h3>Chỉ số (Metrics)</h3>
      <div className="kpi-model-list">
        {state.model.metrics.map(item => {
          const formulaText = item.aggregation === "ratio" && item.denominator
            ? `SUM(${item.column.table}.${item.column.column}) / SUM(${item.denominator.table}.${item.denominator.column})${item.scale && item.scale !== 1 ? ` * ${item.scale}` : ""}`
            : item.aggregation === "count_distinct"
              ? `COUNT(DISTINCT ${item.column.table}.${item.column.column})`
              : `${item.aggregation.toUpperCase()}(${item.column.table}.${item.column.column})`;
          return <div key={item.id} className="metric"><p><span className="kpi-agg-badge">{item.aggregation.toUpperCase()}</span> {item.label} · {formulaText} · {item.unit}{item.filters?.map(filter => ` · ${filter.column.table}.${filter.column.column} = ${filter.value}`).join("")}</p><div className="metric-actions"><button type="button" className="secondary compact-btn" disabled={busy} onClick={() => {
          const indexOf = (ref: { table: string; column: string } | undefined | null) => ref ? state.model.columns.findIndex(column => column.source.table === ref.table && column.source.column === ref.column) : -1;
          const index = (ref: { table: string; column: string } | undefined | null) => { const found = indexOf(ref); return found < 0 ? "" : String(found); };
          setEditingMetricId(item.id);
          setMetric({
            id: item.id,
            label: item.label,
            unit: item.unit,
            aggregation: item.aggregation,
            column: index(item.column),
            denominator: index(item.denominator),
            scale: String(item.scale ?? 1),
            dimension: index(item.dimensions[0]),
          });
          setMetricFilter({ column: index(item.filters?.[0]?.column), value: item.filters?.[0]?.value || "" });
          setFormTab("kpi");
          setFormNotice("");
        }} aria-label={`Chỉnh ${item.label}`}>Chỉnh</button><button type="button" className="secondary compact-btn" disabled={busy} aria-label={`Xem thử ${item.label}`} onClick={() => void run(async () => {
          const result = await workspaceRequest<Omit<NonNullable<typeof preview>, "metricLabel">>(`${base}/${selected}/semantic/preview`, "POST", { revision: state.revision, metric_id: item.id });
          setPreview({ ...result, metricLabel: item.label });
        })}>Xem thử</button><button type="button" className="secondary compact-btn danger-btn" disabled={busy} aria-label={`Xóa ${item.label}`} onClick={() => {
          if (!window.confirm(`Xóa chỉ số “${item.label}” khỏi semantic model?`)) return;
          const next = { ...state.model, metrics: state.model.metrics.filter(m => m.id !== item.id) };
          void run(async () => {
            const result = await workspaceRequest<{ revision: number }>(`${base}/${selected}/semantic`, "PUT", { revision: state.revision, model: next });
            setState({ ...state, revision: result.revision, model: next });
            setPreview(null);
            if (editingMetricId === item.id) {
              setEditingMetricId(null);
              setMetric({ id: "", label: "", unit: "", aggregation: "sum", column: "", denominator: "", scale: "1", dimension: "" });
              setMetricFilter({ column: "", value: "" });
            }
            setFormNotice(`Đã xóa chỉ số ${item.id}.`);
          });
        }}>Xóa</button></div></div>;
        })}
      </div>
      {preview && <div role="status" className="preview-result"><p>Giá trị mẫu {preview.metricLabel}: {preview.value === null ? "Không có dữ liệu" : preview.value.toLocaleString("vi-VN")} {preview.unit}</p><p>Bảng trong kết quả mẫu: {preview.tables.join(", ")}</p><details><summary>Truy vấn</summary><pre>{preview.sql}</pre></details></div>}
      </div>
      <div className="schema-forms source-schema-sidebar">
        <div className="source-form-card">
          <div className="source-form-tabs" role="tablist" aria-label="Cấu hình chỉ số và vùng">
            <button
              type="button"
              role="tab"
              aria-selected={formTab === "kpi"}
              className={`source-form-tab ${formTab === "kpi" ? "active" : ""}`}
              onClick={() => { setFormTab("kpi"); setFormNotice(""); }}
            >
              <span>{editingMetricId ? "Chỉnh chỉ số" : "Thêm chỉ số"}</span>
              <span className="source-form-tab-count">{state.model.metrics.length}</span>
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={formTab === "region"}
              className={`source-form-tab ${formTab === "region" ? "active" : ""}`}
              onClick={() => { setFormTab("region"); setFormNotice(""); }}
            >
              <span>Ánh xạ vùng</span>
              <span className="source-form-tab-count">{regionRows.length}</span>
            </button>
          </div>
          {formNotice && (
            <p role="status" className="member-notice row">
              <AnimatedIcon name="checkmark" size={14} autoplay />
              <span>{formNotice}</span>
            </p>
          )}
          {formTab === "kpi" ? (
            <form className="auth-form" onSubmit={event => {
              event.preventDefault();
              const column = state.model.columns[Number(metric.column)];
              if (!column) return;
              const denominator = metric.aggregation === "ratio" && metric.denominator !== "" ? state.model.columns[Number(metric.denominator)] : null;
              const scaleVal = metric.aggregation === "ratio" ? (Number(metric.scale) > 0 ? Number(metric.scale) : 1) : 1;
              const dimension = metric.dimension === "" ? null : state.model.columns[Number(metric.dimension)];
              const filterColumn = metricFilter.column === "" ? null : state.model.columns[Number(metricFilter.column)];
              const existing = state.model.metrics.find(item => item.id === editingMetricId);
              const updated = {
                ...existing,
                id: metric.id,
                label: metric.label,
                unit: metric.unit,
                aggregation: metric.aggregation,
                column: column.source,
                denominator: denominator ? denominator.source : null,
                scale: scaleVal,
                dimensions: [...(dimension ? [dimension.source] : []), ...(existing?.dimensions.slice(1) || [])],
                filters: [...(filterColumn ? [{ column: filterColumn.source, value: metricFilter.value }] : []), ...(existing?.filters?.slice(1) || [])],
              };
              const next = { ...state.model, metrics: existing ? state.model.metrics.map(item => item.id === editingMetricId ? updated : item) : [...state.model.metrics, updated] };
              const savedId = metric.id;
              void run(async () => {
                const result = await workspaceRequest<{ revision: number }>(`${base}/${selected}/semantic`, "PUT", { revision: state.revision, model: next });
                setState({ ...state, revision: result.revision, model: next });
                setPreview(null);
                setMetric({ id: "", label: "", unit: "", aggregation: "sum", column: "", denominator: "", scale: "1", dimension: "" });
                setMetricFilter({ column: "", value: "" });
                setEditingMetricId(null);
                setFormNotice(existing ? `Đã cập nhật chỉ số ${savedId}.` : `Đã thêm chỉ số ${savedId}.`);
              });
            }}>
              <h4>{editingMetricId ? `Chỉnh chỉ số ${editingMetricId}` : "Thêm chỉ số mới"}</h4>
              <label>Mã chỉ số<input required readOnly={!!editingMetricId} value={metric.id} onChange={e => setMetric({ ...metric, id: e.target.value })}/></label>
              <label>Tên chỉ số<input required value={metric.label} onChange={e => setMetric({ ...metric, label: e.target.value })}/></label>
              <label>Đơn vị<input value={metric.unit} onChange={e => setMetric({ ...metric, unit: e.target.value })}/></label>
              <label>Phép tính<select value={metric.aggregation} onChange={e => setMetric({ ...metric, aggregation: e.target.value })}><option value="sum">SUM</option><option value="count">COUNT</option><option value="count_distinct">COUNT DISTINCT</option><option value="avg">AVG</option><option value="ratio">RATIO (Tỷ lệ)</option></select></label>
              <label>{metric.aggregation === "ratio" ? "Cột tử số" : "Cột"}<select required value={metric.column} onChange={e => setMetric({ ...metric, column: e.target.value })}><option value="">Chọn cột</option>{state.model.columns.map((column, index) => <option key={index} value={index}>{column.source.table}.{column.source.column}</option>)}</select></label>
              {metric.aggregation === "ratio" && (
                <>
                  <label>Cột mẫu số<select required value={metric.denominator} onChange={e => setMetric({ ...metric, denominator: e.target.value })}><option value="">Chọn cột mẫu số</option>{state.model.columns.map((column, index) => <option key={index} value={index}>{column.source.table}.{column.source.column}</option>)}</select></label>
                  <label>Hệ số nhân<input type="number" step="any" min="0.0001" value={metric.scale} onChange={e => setMetric({ ...metric, scale: e.target.value })} /></label>
                </>
              )}
              <label>Chiều biểu đồ<select value={metric.dimension} onChange={e => setMetric({ ...metric, dimension: e.target.value })}><option value="">Không chọn</option>{state.model.columns.map((column, index) => <option key={index} value={index}>{column.source.table}.{column.source.column}</option>)}</select></label>
              <label>Cột lọc điều kiện<select value={metricFilter.column} onChange={e => setMetricFilter({ ...metricFilter, column: e.target.value })}><option value="">Không lọc</option>{state.model.columns.map((column, index) => column.semantic_type === "text" && <option key={index} value={index}>{column.source.table}.{column.source.column}</option>)}</select></label>
              {metricFilter.column !== "" && <label>Giá trị bằng<input required value={metricFilter.value} onChange={e => setMetricFilter({ ...metricFilter, value: e.target.value })}/></label>}
              <div className="row">
                <button className="row" disabled={busy}>
                  {busy && <AnimatedIcon name="loading" size={14} loop autoplay />}
                  <span>{editingMetricId ? "Lưu chỉ số" : "Thêm chỉ số"}</span>
                </button>
                {editingMetricId && <button type="button" className="secondary" onClick={() => { setEditingMetricId(null); setMetric({ id: "", label: "", unit: "", aggregation: "sum", column: "", denominator: "", scale: "1", dimension: "" }); setMetricFilter({ column: "", value: "" }); }}>Hủy chỉnh sửa</button>}
              </div>
            </form>
          ) : (
            <form className="auth-form" onSubmit={event => {
              event.preventDefault();
              const column = state.model.columns[Number(regionColumn)];
              if (!column) return;
              const split = (value: string) => value.split(",").map(item => item.trim()).filter(Boolean);
              const values = Object.fromEntries(
                regionRows
                  .map(row => [row.name.trim(), split(row.values)] as const)
                  .filter(([name]) => Boolean(name))
              );
              const next = { ...state.model, region_mapping: Object.keys(values).length ? { column: column.source, values } : null };
              void run(async () => {
                const result = await workspaceRequest<{ revision: number }>(`${base}/${selected}/semantic`, "PUT", { revision: state.revision, model: next });
                setState({ ...state, revision: result.revision, model: next });
                setPreview(null);
                setFormNotice("Đã lưu ánh xạ vùng.");
              });
            }}>
              <h4>Ánh xạ vùng</h4>
              <p className="hint flush">Dùng để giới hạn người xem theo vùng dữ liệu.</p>
              <label>Cột vùng<select required value={regionColumn} onChange={e => setRegionColumn(e.target.value)}><option value="">Chọn cột</option>{state.model.columns.map((column, index) => <option key={index} value={index}>{column.source.table}.{column.source.column}</option>)}</select></label>
              {(() => {
                const totalRegionPages = Math.max(1, Math.ceil(regionRows.length / REGION_PAGE_SIZE));
                const safeRegionPage = Math.min(regionPage, totalRegionPages);
                const start = (safeRegionPage - 1) * REGION_PAGE_SIZE;
                const visibleRegionRows = regionRows.slice(start, start + REGION_PAGE_SIZE);
                const regionPageItems = getPageItems(safeRegionPage, totalRegionPages);
                return (
                  <>
                    <div className="region-mapping-list">
                      {visibleRegionRows.map((row, localIdx) => {
                        const globalIdx = start + localIdx;
                        return (
                          <div className="region-mapping-item" key={globalIdx}>
                            <div className="row between region-mapping-head">
                              <strong>Vùng #{globalIdx + 1}</strong>
                              <button
                                type="button"
                                className="secondary compact-btn danger-btn row"
                                disabled={busy}
                                onClick={() => {
                                  const nextLength = regionRows.length - 1;
                                  setRegionRows(prev => prev.filter((_, i) => i !== globalIdx));
                                  setRegionPage(p => Math.min(p, Math.max(1, Math.ceil(nextLength / REGION_PAGE_SIZE))));
                                }}
                              >
                                <AnimatedIcon name="trash" size={14} />
                                <span>Xóa</span>
                              </button>
                            </div>
                            <label>Tên vùng
                              <input value={row.name} required placeholder="VD: Miền Bắc hoặc Miền Trung" onChange={e => setRegionRows(prev => prev.map((item, i) => i === globalIdx ? { ...item, name: e.target.value } : item))} />
                            </label>
                            <label>Giá trị trong cột (cách nhau dấu phẩy)
                              <input value={row.values} required placeholder="VD: Miền Bắc hoặc Hà Nội, Hải Phòng" onChange={e => setRegionRows(prev => prev.map((item, i) => i === globalIdx ? { ...item, values: e.target.value } : item))} />
                            </label>
                          </div>
                        );
                      })}
                    </div>
                    {regionRows.length > 0 && (
                      <nav className="pagination-bar region-pagination" aria-label="Phân trang ánh xạ vùng">
                        <button
                          type="button"
                          className="pagination-btn"
                          aria-label="Trang trước"
                          disabled={safeRegionPage <= 1}
                          onClick={() => setRegionPage(p => Math.max(1, p - 1))}
                        >
                          ‹
                        </button>
                        {regionPageItems.map((item, idx) =>
                          item === "ellipsis" ? (
                            <span key={`re-${idx}`} className="pagination-ellipsis" aria-hidden="true">
                              …
                            </span>
                          ) : (
                            <button
                              key={item}
                              type="button"
                              className={`pagination-btn ${item === safeRegionPage ? "active" : ""}`}
                              aria-current={item === safeRegionPage ? "page" : undefined}
                              disabled={totalRegionPages <= 1}
                              onClick={() => setRegionPage(item)}
                            >
                              {item}
                            </button>
                          ),
                        )}
                        <button
                          type="button"
                          className="pagination-btn"
                          aria-label="Trang sau"
                          disabled={safeRegionPage >= totalRegionPages}
                          onClick={() => setRegionPage(p => Math.min(totalRegionPages, p + 1))}
                        >
                          ›
                        </button>
                      </nav>
                    )}
                    <div className="row">
                      <button
                        type="button"
                        className="secondary"
                        disabled={busy}
                        onClick={() => {
                          const nextLength = regionRows.length + 1;
                          setRegionRows(prev => [...prev, { name: "", values: "" }]);
                          setRegionPage(Math.ceil(nextLength / REGION_PAGE_SIZE));
                        }}
                      >
                        Thêm vùng
                      </button>
                      <button className="row" disabled={busy}>
                        {busy && <AnimatedIcon name="loading" size={14} loop autoplay />}
                        <span>Lưu ánh xạ vùng</span>
                      </button>
                    </div>
                  </>
                );
              })()}
            </form>
          )}
        </div>
      </div>
      </div>
      <div className="row confirm-row">
        <button disabled={busy || !state.model.metrics.length} onClick={() => void run(async () => {
          await workspaceRequest(`${base}/${selected}/semantic/confirm`, "POST", { revision: state.revision });
          await load(selected);
          setSourceNotice("");
          await onConfirmed(selected);
        })}>Xác nhận schema</button>
      </div>
      </div>{editing && <aside className="schema-editor" aria-label="Chỉnh schema qua chat"><h3>Chỉnh sửa schema</h3><form className="auth-form" onSubmit={event => {
        event.preventDefault();
        void run(async () => {
          const result = await workspaceRequest<{ revision: number; model: Model; changes: string[] }>(`${base}/${selected}/semantic/messages`, "POST", { revision: state.revision, text: schemaText });
          setState({ ...state, revision: result.revision, model: result.model });
          setSchemaReply(result.changes);
          setSchemaText("");
          setPreview(null);
        });
      }}>
        <label>Chỉnh schema qua chat<textarea required maxLength={1000} value={schemaText} onChange={event => setSchemaText(event.target.value)} placeholder="VD: Đổi tên listings.published_quarter thành Quý; đổi phép tính chỉ số avg_ppsqm thành ratio listings.price_million / listings.area_sqm"/></label>
        <button disabled={busy || !schemaText.trim()}>Áp dụng thay đổi</button>
        {!!schemaReply.length && <div role="status">{schemaReply.map(change => <p key={change}>{change}</p>)}</div>}
      </form></aside>}</div>
    </section>}
  </>;
}
