"use client";

import { useEffect, useRef, useState } from "react";
import type { AgentFallback, Catalog, ChartKind, DashboardWidget, FilterKind, FilterState, MetricChoice, Output } from "@/lib/types";
import { workspaceRequest, WorkspaceError } from "@/lib/workspace";
import { buildDashboardCsv, sanitizeFilename } from "@/lib/csv";
import { buildSnapshotHtml } from "@/lib/snapshot";
import { AnimatedIcon } from "./AnimatedIcon";
import { Dashboard } from "./Dashboard";
import { ContentModal } from "./ContentModal";
import { ShareArtifactModal } from "./ShareArtifactModal";
import { TracePanel } from "./TracePanel";

type View = {
  output: Output | null;
  widgets?: DashboardWidget[];
  published_version: number | null;
  has_unpublished_changes?: boolean;
  next_publish_version?: number;
  clarification: Clarification | null;
  history: { version: number; author: string; approved_by: string | null; approved_at: number | null }[];
  messages: { id: number; role: string; text: string; author: string; created_at: number }[];
};
type Clarification = { question: string; options: string[]; choices?: MetricChoice[] };
export type OpeningTurn = { id: string; question: string; error?: string; clarification?: Clarification; preview?: Output };
export type DashboardTurn =
  | (Output & { status: "preview" })
  | { status: "clarification"; clarification: Clarification }
  | (Output & { status: "error" });

type Props = {
  projectId: string;
  dashboardId: string;
  dashboardTitle: string;
  path: string;
  canEdit: boolean;
  canApprove: boolean;
  memberRegion: string | null;
  regions: string[];
  metrics: Catalog["metrics"];
  openingTurn: OpeningTurn | null;
  onConsumeOpeningTurn: () => void;
  onBack?: () => void;
  onOpenSources?: () => void;
  onDelete?: () => void;
  onChange: () => Promise<void>;
  chatOpen?: boolean;
  onChatOpenChange?: (open: boolean) => void;
  shareTriggerTick?: number;
  focusSection?: { section: "overview" | "trace" | "history"; tick: number } | null;
};

const NO_FILTER: FilterState = { region: "", quarter: "", dimensionValue: "" };
const QUARTERS = ["Q1", "Q2", "Q3", "Q4"];

const QUICK_PROMPTS = [
  "Đổi sang biểu đồ đường",
  "Đổi sang biểu đồ cột",
  "Top 5 theo quận/huyện",
  "Theo khu vực",
  "Cả năm",
];

function downloadCsv(output: Output, title: string, widgets?: DashboardWidget[]) {
  const csv = buildDashboardCsv(output, widgets);
  const blob = new Blob(["\uFEFF" + csv], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `${sanitizeFilename(title)}.csv`;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function WorkspaceDashboard({
  projectId,
  dashboardId,
  dashboardTitle,
  path,
  canEdit,
  canApprove,
  memberRegion,
  regions,
  metrics,
  openingTurn,
  onConsumeOpeningTurn,
  onBack,
  onOpenSources,
  onDelete,
  onChange,
  chatOpen: controlledChatOpen,
  onChatOpenChange,
  shareTriggerTick = 0,
  focusSection = null,
}: Props) {
  const [view, setView] = useState<View | null>(() => openingTurn
    ? { output: openingTurn.preview ?? null, widgets: [], published_version: null, clarification: openingTurn.clarification ?? null, history: [], messages: [] }
    : null);
  const [text, setText] = useState(openingTurn?.error ? openingTurn.question : "");
  const [clarification, setClarification] = useState<Clarification | null>(openingTurn?.clarification ?? null);
  const [turnError, setTurnError] = useState(openingTurn?.error || "");
  const [turnFallback, setTurnFallback] = useState<AgentFallback | null>(null);
  const [region, setRegion] = useState("");
  const [quarter, setQuarter] = useState("");
  const [dimensionValue, setDimensionValue] = useState("");
  const [dimensionOptions, setDimensionOptions] = useState<{ label: string; filter_value?: string | null }[]>([]);
  const [availableQuarters, setAvailableQuarters] = useState<string[] | null>(null);
  const [filterLoading, setFilterLoading] = useState(false);
  const [filterError, setFilterError] = useState("");
  const filterSeq = useRef(0);
  const filterAbort = useRef<AbortController | null>(null);
  const [approval, setApproval] = useState<number | null>(null);
  const [openShareAfterApproval, setOpenShareAfterApproval] = useState(false);
  const [rollbackNotice, setRollbackNotice] = useState("");
  const [shareOpen, setShareOpen] = useState(false);
  const [exportOpen, setExportOpen] = useState(false);
  const [addMetricOpen, setAddMetricOpen] = useState(false);
  const [internalChatOpen, setInternalChatOpen] = useState(true);
  const chatOpen = controlledChatOpen ?? internalChatOpen;
  const setChatOpen = (next: boolean) => {
    setInternalChatOpen(next);
    onChatOpenChange?.(next);
  };
  const [busy, setBusy] = useState(true);
  const [addingWidget, setAddingWidget] = useState(false);
  const [error, setError] = useState("");
  const [blocked, setBlocked] = useState<Output | null>(null);
  const [scope, setScope] = useState<Output["plan"]>(openingTurn?.preview?.plan);
  const [ratio, setRatio] = useState(68);
  const layoutRef = useRef<HTMLDivElement>(null);
  const chatScrollRef = useRef<HTMLDivElement>(null);
  const exportMenuRef = useRef<HTMLDivElement>(null);
  const addMetricMenuRef = useRef<HTMLDivElement>(null);
  const overviewRef = useRef<HTMLElement>(null);
  const techDrawerRef = useRef<HTMLDetailsElement>(null);
  const traceBlockRef = useRef<HTMLDivElement>(null);
  const historyBlockRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!focusSection) return;
    if (focusSection.section === "overview") {
      overviewRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
      return;
    }
    if (techDrawerRef.current) {
      techDrawerRef.current.open = true;
    }
    requestAnimationFrame(() => {
      const target = focusSection.section === "trace" ? traceBlockRef.current : historyBlockRef.current;
      target?.scrollIntoView({ behavior: "smooth", block: "start" });
    });
  }, [focusSection]);

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        setExportOpen(false);
        setAddMetricOpen(false);
        setApproval(null);
        setOpenShareAfterApproval(false);
      }
    }
    function onPointerDown(event: PointerEvent) {
      if (exportOpen && exportMenuRef.current && !exportMenuRef.current.contains(event.target as Node)) {
        setExportOpen(false);
      }
      if (addMetricOpen && addMetricMenuRef.current && !addMetricMenuRef.current.contains(event.target as Node)) {
        setAddMetricOpen(false);
      }
    }
    window.addEventListener("keydown", onKeyDown);
    window.addEventListener("pointerdown", onPointerDown);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      window.removeEventListener("pointerdown", onPointerDown);
    };
  }, [exportOpen, addMetricOpen]);

  const output = view?.output;
  const widgets = view?.widgets || [];
  const plan = output?.plan;
  const metric = plan ? metrics[plan.metric] : undefined;
  const regionChoices = regions.filter(r => (!memberRegion || r === memberRegion) && (!scope?.region || r === scope.region));
  const scopeQuarters = QUARTERS.filter(q => !scope?.quarter || q === scope.quarter);
  const quarterHasData = (q: string) => !availableQuarters || availableQuarters.includes(q);
  const showQuarterFilter = !!output && (output.source_kind !== "custom" || !!output.supports_quarter);
  const selectableQuarters = showQuarterFilter ? scopeQuarters.filter(quarterHasData) : [];
  const showDimensionFilter = !!output?.result?.dimension_filterable && !scope?.dimension_value;
  const dimensionLabels = showDimensionFilter ? dimensionOptions.filter(item => item.filter_value).map(item => item.label) : [];
  const hasFilter = !!(region || quarter || dimensionValue);

  useEffect(() => {
    let active = true;
    workspaceRequest<View>(path).then(data => {
      if (active) {
        setView(data);
        setScope(data.output?.plan);
        setDimensionOptions(data.output?.result?.series || []);
        setClarification(data.clarification);
      }
    }).catch(e => {
      if (active) setError(e.message);
    }).finally(() => {
      if (active) setBusy(false);
    });
    return () => { active = false; };
  }, [path]);

  // Quarters that actually hold data for this dashboard's scope; null = unknown, keep Q1–Q4 selectable.
  const outputVersion = view?.output?.version;
  useEffect(() => {
    let active = true;
    workspaceRequest<{ quarters: string[] | null }>(`${path}/filter-options`)
      .then(data => { if (active) setAvailableQuarters(data.quarters); })
      .catch(() => { if (active) setAvailableQuarters(null); });
    return () => { active = false; };
  }, [path, outputVersion]);

  useEffect(() => () => filterAbort.current?.abort(), []);

  useEffect(() => {
    if (chatScrollRef.current) {
      chatScrollRef.current.scrollTop = chatScrollRef.current.scrollHeight;
    }
  }, [view?.messages.length]);

  function cancelPendingFilter() {
    filterAbort.current?.abort();
    filterAbort.current = null;
    filterSeq.current += 1;
    setFilterLoading(false);
    setFilterError("");
  }

  async function loadOriginal() {
    cancelPendingFilter();
    const original = await workspaceRequest<View>(path);
    setView(original);
    setScope(original.output?.plan);
    setDimensionOptions(original.output?.result?.series || []);
    setClarification(original.clarification);
    setRegion("");
    setQuarter("");
    setDimensionValue("");
    return original;
  }

  async function perform(action: () => Promise<unknown>, reportError = setError) {
    setBusy(true);
    setError("");
    try {
      await action();
    } catch (e) {
      if (e instanceof WorkspaceError && e.status === 409) {
        setApproval(null);
        setOpenShareAfterApproval(false);
        setClarification(null);
        setBlocked(null);
        try {
          await loadOriginal();
          await onChange();
        } catch (reloadError) {
          reportError(`${e.message} ${(reloadError as Error).message}`);
          return;
        }
        reportError(`${e.message} Hãy kiểm tra bản vừa tải trước khi tiếp tục.`);
      } else {
        reportError((e as Error).message);
      }
    } finally {
      setBusy(false);
    }
  }

  async function send(message: string, metricId?: string) {
    onConsumeOpeningTurn();
    setApproval(null);
    setBlocked(null);
    setTurnError("");
    setTurnFallback(null);
    const turn = await workspaceRequest<DashboardTurn>(`${path}/messages`, "POST", {
      text: message,
      metric_id: metricId,
      expected_version: output?.version ?? 0,
    });
    if (turn.status === "error") {
      setBlocked(turn);
      setTurnFallback(turn.error?.fallback ?? null);
      setTurnError(turn.error?.message || "Không thể tạo bản xem trước.");
      return;
    }
    setText("");
    if (turn.status === "clarification") {
      setClarification(turn.clarification);
    } else {
      setClarification(null);
      setView(current => ({
        output: turn,
        widgets: current?.widgets || [],
        published_version: current?.published_version ?? null,
        history: current?.history || [],
        messages: current?.messages || [],
        clarification: null,
      }));
      setScope(turn.plan);
      cancelPendingFilter();
      setRegion("");
      setQuarter("");
      setDimensionValue("");
    }
    try {
      await loadOriginal();
      if (turn.status === "preview") await onChange();
    } catch (cause) {
      setError((cause as Error).message);
    }
  }

  async function addMetricWidget(metricId: string, label: string) {
    setAddMetricOpen(false);
    setAddingWidget(true);
    try {
      const turn = await workspaceRequest<DashboardTurn>(`${path}/messages`, "POST", {
        text: label,
        metric_id: metricId,
        expected_version: output?.version ?? 0,
      });
      if (turn.status === "error") {
        throw new Error(turn.error?.message || "Không thể thêm chỉ số này.");
      }
      if (turn.status === "preview") {
        await workspaceRequest(`${path}/widgets`, "POST", { title: label, col_span: 1 });
      }
      await loadOriginal();
      await onChange();
    } finally {
      setAddingWidget(false);
    }
  }

  async function toggleWidgetSpan(widget: DashboardWidget) {
    await workspaceRequest(`${path}/widgets/${widget.id}`, "PATCH", {
      col_span: widget.col_span === 2 ? 1 : 2,
    });
    await loadOriginal();
    await onChange();
  }

  async function refreshCurrentView() {
    if (hasFilter) {
      await applyFilters({ region, quarter, dimensionValue });
    } else {
      await loadOriginal();
    }
    await onChange();
  }

  async function updateWidgetDisplay(widgetId: string, patch: { chart?: ChartKind; axis?: "series" | "by_quarter" | "by_region" }) {
    await workspaceRequest(`${path}/widgets/${widgetId}`, "PATCH", patch);
    await refreshCurrentView();
  }

  async function updatePrimaryChart(chart: ChartKind) {
    await workspaceRequest(`${path}/display`, "PATCH", { chart });
    await refreshCurrentView();
  }

  async function deleteWidget(widgetId: string) {
    await workspaceRequest(`${path}/widgets/${widgetId}`, "DELETE");
    await loadOriginal();
    await onChange();
  }

  async function reorderWidgets(widgetIds: string[]) {
    setView(current => {
      if (!current?.widgets?.length) return current;
      const byId = new Map(current.widgets.map(w => [w.id, w]));
      const next = widgetIds.map(id => byId.get(id)).filter((w): w is DashboardWidget => !!w);
      return { ...current, widgets: next };
    });
    try {
      await workspaceRequest(`${path}/widgets/reorder`, "PUT", { widget_ids: widgetIds });
      await loadOriginal();
      await onChange();
    } catch (cause) {
      setError((cause as Error).message);
      await loadOriginal();
    }
  }

  // Filters apply as soon as they change. Only the latest request may update the view:
  // earlier ones are aborted, and a late reply from an older request is ignored.
  async function applyFilters(next: FilterState) {
    setRegion(next.region);
    setQuarter(next.quarter);
    setDimensionValue(next.dimensionValue);
    setApproval(null);
    filterAbort.current?.abort();
    const controller = new AbortController();
    filterAbort.current = controller;
    const seq = ++filterSeq.current;
    setFilterLoading(true);
    setFilterError("");
    const params = new URLSearchParams();
    if (next.region) params.set("region", next.region);
    if (next.quarter) params.set("quarter", next.quarter);
    if (next.dimensionValue) params.set("dimension_value", next.dimensionValue);
    const query = params.toString();
    try {
      const data = await workspaceRequest<View>(query ? `${path}?${query}` : path, "GET", undefined, controller.signal);
      if (seq === filterSeq.current) setView(data);
    } catch (e) {
      if (seq !== filterSeq.current || controller.signal.aborted) return;
      setFilterError((e as Error).message);
    } finally {
      if (seq === filterSeq.current) {
        setFilterLoading(false);
        filterAbort.current = null;
      }
    }
  }

  function changeFilter(patch: Partial<FilterState>) {
    void applyFilters({ region, quarter, dimensionValue, ...patch });
  }

  function selectFromChart(kind: FilterKind, label: string) {
    if (busy) return;
    if (kind === "region") {
      if (regionChoices.includes(label) || region === label) changeFilter({ region: region === label ? "" : label });
    } else if (kind === "quarter") {
      if (selectableQuarters.includes(label) || quarter === label) changeFilter({ quarter: quarter === label ? "" : label });
    } else {
      const option = dimensionOptions.find(item => item.label === label && item.filter_value);
      if (option?.filter_value) changeFilter({ dimensionValue: dimensionValue === option.filter_value ? "" : option.filter_value });
    }
  }

  async function startApproval() {
    const original = await loadOriginal();
    if (!original.output) {
      setError("Cần tạo ít nhất 1 bản xem trước trước khi phát hành.");
      return;
    }
    const dirty = original.has_unpublished_changes ?? (original.published_version == null || original.output.version !== original.published_version);
    if (!dirty) {
      await onChange();
      return;
    }
    setApproval(original.next_publish_version ?? ((original.published_version ?? 0) + 1));
  }

  async function publish() {
    const shouldShare = openShareAfterApproval;
    await workspaceRequest(`${path}/approve`, "POST", { version: approval });
    setApproval(null);
    setOpenShareAfterApproval(false);
    setRollbackNotice("");
    await loadOriginal();
    await onChange();
    if (shouldShare) setShareOpen(true);
  }

  async function rollbackToVersion(targetVersion: number) {
    if (busy || !canEdit) return;
    if (!window.confirm(`Khôi phục dashboard về phiên bản đã phát hành v${targetVersion}? Các thay đổi chưa phát hành hiện tại sẽ được thay thế bằng v${targetVersion}.`)) {
      return;
    }
    await perform(async () => {
      const res = await workspaceRequest<{ ok: boolean; version: number; published: boolean }>(
        `${path}/rollback`,
        "POST",
        { version: targetVersion },
      );
      await loadOriginal();
      await onChange();
      setRollbackNotice(
        res.published
          ? `Đã khôi phục dashboard về phiên bản v${res.version}.`
          : `Đã khôi phục bản nháp về v${res.version}. Bấm Phát hành để cập nhật cho người xem.`,
      );
    });
  }

  function requestShare() {
    if (busy || !output || !canApprove) return;
    if (isPublishedCurrent) {
      setShareOpen(true);
      return;
    }
    if (!clarification) {
      setOpenShareAfterApproval(true);
      void perform(startApproval);
    } else if (view?.published_version) {
      setShareOpen(true);
    }
  }

  const shareTriggerRef = useRef<() => void>(() => {});
  shareTriggerRef.current = requestShare;

  useEffect(() => {
    if (shareTriggerTick > 0) {
      shareTriggerRef.current();
    }
  }, [shareTriggerTick]);

  const chat = view && canEdit && chatOpen && (
    <aside className="dashboard-chat panel studio-chat-pane" aria-label="Hội thoại dashboard">
      <div className="copilot-head">
        <div className="copilot-title">
          <span className="copilot-orb" aria-hidden="true">
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <path d="M12 3l1.9 5.8L20 11l-6.1 2.2L12 19l-1.9-5.8L4 11l6.1-2.2z" />
            </svg>
          </span>
          <div>
            <h3>AI Dashboard Copilot</h3>
            <small>Ngữ cảnh đa lượt · Tinh chỉnh trực tiếp</small>
          </div>
        </div>
        <button type="button" className="secondary compact-btn" onClick={() => setChatOpen(false)}>Ẩn</button>
      </div>

      {(!!view.messages.length || busy) && (
        <div className="chat-bubbles" ref={chatScrollRef} aria-label="Lịch sử hội thoại">
          {view.messages.map(message => (
            <div key={message.id} className={message.role === "user" ? "chat-bubble user" : "chat-bubble agent"}>
              <small>{message.role === "user" ? message.author : "Trợ lý"}</small>
              <p>{message.text}</p>
            </div>
          ))}
          {busy && (
            <div className="chat-bubble agent loading-bubble" role="status" aria-live="polite">
              <AnimatedIcon name="loading" size={14} loop autoplay />
              <span>Trợ lý đang phân tích…</span>
            </div>
          )}
        </div>
      )}

      <div className="quick-chips" aria-label="Gợi ý chỉnh sửa nhanh">
        {QUICK_PROMPTS.map(prompt => (
          <button
            key={prompt}
            type="button"
            className="chip-btn"
            disabled={busy}
            onClick={() => setText(prompt)}
          >
            {prompt}
          </button>
        ))}
      </div>

      <form onSubmit={event => { event.preventDefault(); void perform(() => send(text), setTurnError); }}>
        <label htmlFor="prompt" className="sr-only">Yêu cầu hoặc tinh chỉnh dashboard</label>
        {turnError && (
          <div className="error" role="alert">
            <p className="error-text row">
              <AnimatedIcon name="alert" size={16} autoplay />
              <span>{turnError}</span>
            </p>
            <div className="quick-chips">
              {turnFallback?.suggestions?.map(item => (
                <button
                  key={item.id}
                  type="button"
                  className="chip-btn"
                  disabled={busy}
                  onClick={() => void perform(() => send(item.label, item.id), setTurnError)}
                >
                  Chỉ số: {item.label}
                </button>
              ))}
              {turnFallback?.scope_options?.map(opt => (
                <button
                  key={opt}
                  type="button"
                  className="chip-btn"
                  disabled={busy}
                  onClick={() => void perform(() => send(opt), setTurnError)}
                >
                  {opt}
                </button>
              ))}
              {turnFallback?.prompts?.slice(0, 2).map(prompt => (
                <button
                  key={prompt}
                  type="button"
                  className="chip-btn"
                  disabled={busy}
                  onClick={() => void perform(() => send(prompt), setTurnError)}
                >
                  {prompt}
                </button>
              ))}
              {turnFallback?.can_open_source && onOpenSources && (
                <button
                  type="button"
                  className="chip-btn"
                  disabled={busy}
                  onClick={onOpenSources}
                >
                  Cấu hình Nguồn dữ liệu →
                </button>
              )}
              {!turnFallback && (
                <>
                  <button type="button" className="chip-btn" disabled={busy} onClick={() => setText("Đơn giá/m² bình quân theo tháng")}>
                    Thử: Đơn giá/m² theo tháng
                  </button>
                  <button type="button" className="chip-btn" disabled={busy} onClick={() => setText("Số lượng tin rao theo khu vực")}>
                    Thử: Tin rao theo khu vực
                  </button>
                </>
              )}
            </div>
          </div>
        )}
        <textarea
          id="prompt"
          maxLength={1000}
          required
          disabled={busy}
          value={text}
          onChange={event => setText(event.target.value)}
          onKeyDown={event => {
            if (event.key === "Enter" && !event.shiftKey && !busy && text.trim()) {
              event.preventDefault();
              void perform(() => send(text), setTurnError);
            }
          }}
          placeholder="Ví dụ: Đổi sang biểu đồ đường · Top 5 theo quận/huyện · lọc loại hình = Nhà"
        />
        <div className="row between chat-submit-row">
          <small className="hint">Enter để gửi · Shift+Enter xuống dòng</small>
          <button className="compact-btn row" disabled={busy || !text.trim()}>
            {busy && <AnimatedIcon name="loading" size={14} loop autoplay />}
            <span>{busy ? "Đang cập nhật…" : "Cập nhật xem trước"}</span>
          </button>
        </div>

        {clarification && (
          <fieldset className="clarification">
            <legend>{clarification.question}</legend>
            <div className="row">
              {clarification.choices?.length ? clarification.choices.map(choice => (
                <button
                  key={choice.id}
                  type="button"
                  className="secondary"
                  disabled={busy}
                  onClick={() => void perform(() => send(choice.label, choice.id), setTurnError)}
                >
                  {choice.label}{clarification.choices?.some(other => other.id !== choice.id && other.label === choice.label) && ` (${choice.id})`}
                </button>
              )) : clarification.options.map(label => (
                <button key={label} type="button" className="secondary" disabled={busy} onClick={() => void perform(() => send(label), setTurnError)}>
                  {label}
                </button>
              ))}
            </div>
          </fieldset>
        )}
      </form>
    </aside>
  );

  const showSplit = canEdit && chatOpen;
  const hasUnpublishedChanges = !!(output && (view?.has_unpublished_changes ?? (view?.published_version == null || output.version !== view.published_version)));
  const isPublishedCurrent = !!(output && view?.published_version != null && !hasUnpublishedChanges);
  const nextPublishVersion = view?.next_publish_version ?? ((view?.published_version ?? 0) + 1);
  const versionKey = `${view?.published_version ?? 0}:${hasUnpublishedChanges ? "draft" : "pub"}`;

  return (
    <>
      {error && (
        <p className="error row" role="alert">
          <AnimatedIcon name="alert" size={16} autoplay />
          <span>{error}</span>
        </p>
      )}
      {!view && !busy && <button className="secondary" onClick={() => void perform(loadOriginal)}>Tải lại dashboard</button>}

      <section ref={overviewRef} className="panel studio-header">
        <div className="studio-title-group">
          {onBack && (
            <button type="button" className="secondary compact-btn" onClick={onBack}>
              ← Danh sách
            </button>
          )}
          <div className="studio-title">
            <div className="row studio-title-row">
              <h2>{dashboardTitle}</h2>
              {output && (
                <span className={isPublishedCurrent ? "published-status" : "draft-status"}>
                  {isPublishedCurrent
                    ? `Đã phát hành · v${view?.published_version}`
                    : view?.published_version
                      ? `Bản nháp · từ v${view.published_version}`
                      : "Bản nháp"}
                </span>
              )}
              {widgets.length > 0 && <span className="version-badge">{widgets.length} widget</span>}
            </div>
          </div>
        </div>

        <div className="studio-actions">
          {canEdit && Object.keys(metrics).length > 0 && (
            <div className="export-menu-wrap" ref={addMetricMenuRef}>
              <button
                type="button"
                className="secondary compact-btn"
                disabled={busy}
                aria-expanded={addMetricOpen}
                aria-haspopup="menu"
                onClick={() => setAddMetricOpen(v => !v)}
              >
                + Thêm chỉ số
              </button>
              {addMetricOpen && (
                <div className="export-dropdown add-metric-dropdown" role="menu">
                  {Object.entries(metrics).map(([metricId, info]) => (
                    <button
                      key={metricId}
                      type="button"
                      role="menuitem"
                      disabled={busy}
                      onClick={() => void perform(() => addMetricWidget(metricId, info.label))}
                    >
                      <span>{info.label}</span>
                      <small>{info.unit}</small>
                    </button>
                  ))}
                </div>
              )}
            </div>
          )}
          {canApprove && !isPublishedCurrent && approval === null && (
            <button
              type="button"
              className="secondary compact-btn"
              disabled={busy || !output || !!clarification}
              title={!output ? "Tạo ít nhất 1 bản xem trước để xuất bản" : undefined}
              onClick={() => void perform(startApproval)}
            >
              {output ? `Phát hành v${nextPublishVersion}` : "Phát hành"}
            </button>
          )}
          {canApprove && (
            <button
              type="button"
              className="drive-share-btn"
              disabled={busy || !output || (!!clarification && !view?.published_version)}
              title={!output ? "Tạo bản xem trước để chia sẻ dashboard" : isPublishedCurrent ? `Chia sẻ bản phát hành v${view?.published_version}` : "Kiểm tra và xác nhận phát hành trước khi chia sẻ"}
              onClick={requestShare}
            >
              <svg aria-hidden="true" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <circle cx="18" cy="5" r="3" />
                <circle cx="6" cy="12" r="3" />
                <circle cx="18" cy="19" r="3" />
                <line x1="8.59" y1="13.51" x2="15.42" y2="17.49" />
                <line x1="15.41" y1="6.51" x2="8.59" y2="10.49" />
              </svg>
              <span>Chia sẻ</span>
            </button>
          )}
          <div className="export-menu-wrap" ref={exportMenuRef}>
            <button
              type="button"
              className="secondary compact-btn row"
              disabled={!output}
              aria-expanded={exportOpen}
              aria-haspopup="menu"
              title={!output ? "Tạo bản xem trước để xuất file" : undefined}
              onClick={() => setExportOpen(v => !v)}
            >
              <AnimatedIcon name="download" size={14} />
              <span>Xuất</span>
            </button>
            {exportOpen && output && (
              <div className="export-dropdown" role="menu">
                <button
                  type="button"
                  role="menuitem"
                  onClick={() => {
                    setExportOpen(false);
                    window.print();
                  }}
                >
                  In / Lưu PDF
                </button>
                <button
                  type="button"
                  role="menuitem"
                  onClick={() => {
                    setExportOpen(false);
                    const url = URL.createObjectURL(new Blob([buildSnapshotHtml(output, widgets, { approved: isPublishedCurrent })], { type: "text/html;charset=utf-8" }));
                    const link = document.createElement("a");
                    link.href = url;
                    link.download = `${sanitizeFilename(dashboardTitle)}.html`;
                    link.click();
                    setTimeout(() => URL.revokeObjectURL(url), 1000);
                  }}
                >
                  {isPublishedCurrent ? "Tải file HTML" : "Tải file HTML (bản nháp)"}
                </button>
                <button
                  type="button"
                  role="menuitem"
                  onClick={() => {
                    setExportOpen(false);
                    downloadCsv(output, dashboardTitle, widgets);
                  }}
                >
                  Xuất dữ liệu CSV
                </button>
                {canEdit && onDelete && (
                  <button
                    type="button"
                    role="menuitem"
                    className="danger-item row"
                    onClick={() => {
                      setExportOpen(false);
                      onDelete();
                    }}
                  >
                    <AnimatedIcon name="trash" size={14} />
                    <span>Xóa dashboard này</span>
                  </button>
                )}
              </div>
            )}
          </div>
        </div>
      </section>

      {view && (
        <div
          ref={layoutRef}
          className={showSplit ? "dashboard-workspace" : "dashboard-workspace viewer"}
          style={{ "--dashboard-ratio": `${ratio}%` } as React.CSSProperties}
        >
          <div className="dashboard-content">
            {!output ? (
              busy ? (
                <div className="panel dashboard-empty-canvas" role="status" aria-live="polite">
                  <AnimatedIcon name="loading" size={24} loop autoplay />
                  <strong>Đang phân tích yêu cầu và dựng biểu đồ…</strong>
                  <p className="hint flush">Số liệu sẽ xuất hiện tại đây ngay khi truy vấn hoàn tất.</p>
                </div>
              ) : (
                <div className="panel dashboard-empty-guide">
                  <div>
                    <span className="eyebrow">HƯỚNG DẪN NHANH</span>
                    <h3>Bắt đầu tạo dashboard của bạn</h3>
                    <p className="hint flush">
                      {canEdit
                        ? "Nhập câu hỏi ở khung Trợ lý bên phải hoặc chọn một gợi ý bên dưới để tạo biểu đồ đầu tiên."
                        : "Chưa có bản phát hành nào cho dashboard này."}
                    </p>
                  </div>
                  {canEdit && (
                    <>
                      <ol className="empty-guide-steps">
                        <li><strong>1. Đặt câu hỏi:</strong> Mô tả chỉ số, vùng, quý hoặc Top N bằng tiếng Việt tự nhiên.</li>
                        <li><strong>2. Ghim nhiều biểu đồ:</strong> Dùng <em>+ Thêm chỉ số</em>, kéo thả <code>⋮⋮</code> để sắp xếp bố cục.</li>
                        <li><strong>3. Đổi kiểu hiển thị:</strong> Chọn nhanh 13 dạng biểu đồ kiểu Power BI (Cột, Đường, Vùng, Kết hợp, Treemap, Phễu, Radar, Bảng…).</li>
                      </ol>
                      <div className="empty-guide-prompts" aria-label="Câu hỏi gợi ý">
                        {[
                          "Đơn giá/m² bình quân theo tháng",
                          "Số lượng tin rao theo khu vực",
                          "Top 5 quận/huyện có đơn giá cao nhất",
                          "Tổng giá trị rao bán theo loại hình BĐS",
                        ].map(sample => (
                          <button
                            key={sample}
                            type="button"
                            className="chip-btn"
                            disabled={busy}
                            onClick={() => void perform(() => send(sample), setTurnError)}
                          >
                            {sample}
                          </button>
                        ))}
                      </div>
                    </>
                  )}
                  {canEdit && !!blocked?.trace?.length && <TracePanel trace={blocked.trace} sql={blocked.sql} />}
                </div>
              )
            ) : (
              <>
                {(regionChoices.length > 0 || showQuarterFilter || showDimensionFilter) && (
                  <section className="panel filterbar compact-filterbar" aria-busy={filterLoading} aria-label="Bộ lọc">
                    {filterLoading && <div className="filter-progress" role="progressbar" aria-label="Đang lọc dữ liệu" />}
                    {regionChoices.length > 0 && (
                      <label>
                        Vùng dữ liệu
                        <select value={region} disabled={busy} onChange={event => changeFilter({ region: event.target.value })}>
                          <option value="">Theo dashboard</option>
                          {regionChoices.map(r => <option key={r} value={r}>{r}</option>)}
                        </select>
                      </label>
                    )}
                    {showQuarterFilter && (
                      <label>
                        Quý
                        <select value={quarter} disabled={busy} onChange={event => changeFilter({ quarter: event.target.value })}>
                          <option value="">Theo dashboard</option>
                          {scopeQuarters.map(q => (
                            <option key={q} value={q} disabled={!quarterHasData(q) && q !== quarter}>
                              {quarterHasData(q) ? q : `${q} · không có dữ liệu`}
                            </option>
                          ))}
                        </select>
                      </label>
                    )}
                    {showDimensionFilter && (
                      <label>
                        {output.result?.dimension_label || "Chiều phân tích"}
                        <select value={dimensionValue} disabled={busy} onChange={event => changeFilter({ dimensionValue: event.target.value })}>
                          <option value="">Tất cả</option>
                          {dimensionOptions.filter(option => option.filter_value).map(option => (
                            <option key={option.filter_value} value={option.filter_value!}>{option.label}</option>
                          ))}
                        </select>
                      </label>
                    )}
                    {hasFilter && (
                      <button type="button" disabled={busy} className="secondary compact-btn" onClick={() => void applyFilters(NO_FILTER)}>Bỏ lọc</button>
                    )}
                  </section>
                )}

                {canEdit && Object.keys(metrics).length > 1 && (
                  <div className="quick-metric-strip" aria-label="Thêm nhanh chỉ số vào dashboard">
                    <span className="quick-metric-strip-label">Thêm chỉ số khác:</span>
                    <div className="quick-metric-pills">
                      {Object.entries(metrics).map(([metricId, info]) => {
                        const alreadyPinned = widgets.some(w => w.title === info.label || w.output.plan?.metric === metricId);
                        return (
                          <button
                            key={metricId}
                            type="button"
                            className={`chip-btn ${alreadyPinned ? "active" : ""}`}
                            disabled={busy}
                            title={alreadyPinned ? "Đã có trên dashboard — bấm để thêm bản nữa" : `Ghim ${info.label} vào dashboard`}
                            onClick={() => void perform(() => addMetricWidget(metricId, info.label))}
                          >
                            + {info.label}
                          </button>
                        );
                      })}
                    </div>
                  </div>
                )}

                {filterError ? (
                  <div className="panel filter-empty" role="status">
                    <h3>Không có kết quả cho bộ lọc này</h3>
                    <p className="hint">{filterError}</p>
                    <button type="button" className="secondary" disabled={busy} onClick={() => void applyFilters(NO_FILTER)}>Bỏ lọc</button>
                  </div>
                ) : (
                  <div className={filterLoading ? "filter-target is-loading" : "filter-target"}>
                    <Dashboard
                      output={output}
                      metric={metric}
                      widgets={widgets}
                      dashboardId={dashboardId}
                      versionKey={versionKey}
                      updating={busy && !addingWidget}
                      addingWidget={addingWidget}
                      onToggleWidgetSpan={canEdit ? (w => void perform(() => toggleWidgetSpan(w))) : undefined}
                      onUpdateWidget={canEdit ? ((id, patch) => void perform(() => updateWidgetDisplay(id, patch))) : undefined}
                      onChangePrimaryChart={canEdit ? (chart => void perform(() => updatePrimaryChart(chart))) : undefined}
                      onDeleteWidget={canEdit ? (id => void perform(() => deleteWidget(id))) : undefined}
                      onReorderWidgets={canEdit ? (ids => void reorderWidgets(ids)) : undefined}
                      filter={{
                        selection: {
                          region: region || null,
                          quarter: quarter || null,
                          dimension: dimensionOptions.find(item => item.filter_value === dimensionValue)?.label || null,
                        },
                        options: { region: regionChoices, quarter: selectableQuarters, dimension: dimensionLabels },
                        onSelect: selectFromChart,
                      }}
                    />
                  </div>
                )}

                {(canEdit || !!view.history.length) && (
                  <details ref={techDrawerRef} className="panel tech-drawer">
                    <summary>SQL, trace và lịch sử phiên bản ({view.history.length})</summary>
                    <div className="tech-drawer-body">
                      {canEdit && (
                        <div ref={traceBlockRef}>
                          <TracePanel trace={output.trace} sql={output.sql} widgets={widgets} />
                        </div>
                      )}
                        <div ref={historyBlockRef} className="panel history-panel">
                          <div className="row between wrap" style={{ marginBottom: 10 }}>
                            <div>
                              <h3>Lịch sử phiên bản</h3>
                              <p className="hint flush">Chỉ ghi nhận phiên bản khi phát hành. Bấm vào một phiên bản để khôi phục (rollback).</p>
                            </div>
                            {rollbackNotice && <span className="published-status" role="status">{rollbackNotice}</span>}
                          </div>
                          {view.history.length > 0 ? (
                            <div className="history-version-list" role="list">
                              {view.history.map(v => {
                                const isCurrent = v.version === view.published_version && !hasUnpublishedChanges;
                                const canRollbackThis = canEdit && !isCurrent;
                                return (
                                  <button
                                    key={v.version}
                                    type="button"
                                    role="listitem"
                                    className={`history-version-item ${isCurrent ? "current" : ""}`}
                                    disabled={busy || !canRollbackThis}
                                    title={canRollbackThis ? `Khôi phục về phiên bản v${v.version}` : "Đang là phiên bản hiện tại"}
                                    onClick={() => {
                                      if (canRollbackThis) void rollbackToVersion(v.version);
                                    }}
                                  >
                                    <div className="history-version-meta">
                                      <span className="version-badge">v{v.version}</span>
                                      {isCurrent && <span className="published-status">Đang sử dụng</span>}
                                      <span className="history-version-text">
                                        Phát hành bởi <strong>{v.approved_by || v.author}</strong>
                                        {v.approved_at ? ` · ${new Date(v.approved_at * 1000).toLocaleString("vi-VN")}` : ""}
                                      </span>
                                    </div>
                                    {canRollbackThis && (
                                      <span className="history-rollback-tag">Khôi phục v{v.version} ↺</span>
                                    )}
                                  </button>
                                );
                              })}
                            </div>
                          ) : (
                            <p className="hint flush">Chưa có phiên bản nào được phát hành. Bấm <strong>Phát hành v1</strong> để lưu phiên bản đầu tiên.</p>
                          )}
                        </div>
                    </div>
                  </details>
                )}
              </>
            )}
          </div>

          {showSplit && (
            <div
              className="dashboard-divider"
              role="separator"
              tabIndex={0}
              aria-label="Điều chỉnh kích thước dashboard và hội thoại"
              aria-orientation="vertical"
              aria-valuemin={35}
              aria-valuemax={75}
              aria-valuenow={Math.round(ratio)}
              onKeyDown={event => {
                if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
                  event.preventDefault();
                  setRatio(value => Math.max(35, Math.min(75, value + (event.key === "ArrowLeft" ? -5 : 5))));
                } else if (event.key === "Home") {
                  event.preventDefault();
                  setRatio(68);
                }
              }}
              onPointerDown={event => { event.currentTarget.setPointerCapture(event.pointerId); }}
              onPointerMove={event => {
                if (!event.currentTarget.hasPointerCapture(event.pointerId) || !layoutRef.current) return;
                const rect = layoutRef.current.getBoundingClientRect();
                setRatio(Math.max(35, Math.min(75, (event.clientX - rect.left) / rect.width * 100)));
              }}
            />
          )}
          {chat}
        </div>
      )}

      {approval !== null && output && (
        <ContentModal onClose={() => { setApproval(null); setOpenShareAfterApproval(false); }}>
          <section className="modal approval-review" role="dialog" aria-modal="true" aria-labelledby="approval-title">
            <h2 id="approval-title">Xác nhận phát hành v{approval}</h2>
            <p className="hint">Sau khi phát hành, số liệu của phiên bản này được giữ nguyên cho người xem và các liên kết chia sẻ.</p>
            <p><strong>{output.metric_definition?.label || metric?.label || plan?.metric}</strong> · {plan?.region || "Toàn bộ"} · {output.result?.time_scope || plan?.quarter || "Toàn bộ thời gian dữ liệu"}{widgets.length > 0 ? ` · ${widgets.length} widget` : ""}</p>
            <p>Nguồn: {output.result?.source} · Đơn vị: {output.result?.unit}</p>
            {plan?.dimension_value != null && <p>Bộ lọc: {output.result?.dimension_label || "Chiều phân tích"} = {plan.dimension_value}</p>}
            <p>Định nghĩa: {output.metric_definition?.formula || metric?.formula || "Không có định nghĩa"}</p>
            {!!output.warnings?.length && <div role="status">{output.warnings.map(warning => <p key={warning}>{warning}</p>)}</div>}
            <div className="row end">
              <button className="secondary" disabled={busy} onClick={() => { setApproval(null); setOpenShareAfterApproval(false); }}>Hủy</button>
              {openShareAfterApproval && view?.published_version && (
                <button
                  type="button"
                  className="secondary"
                  disabled={busy}
                  onClick={() => {
                    setApproval(null);
                    setOpenShareAfterApproval(false);
                    setShareOpen(true);
                  }}
                >
                  Chia sẻ bản đã phát hành v{view.published_version}
                </button>
              )}
              <button autoFocus disabled={busy} onClick={() => void perform(publish)}>Xác nhận phát hành</button>
            </div>
          </section>
        </ContentModal>
      )}

      {shareOpen && view?.published_version && (
        <ShareArtifactModal
          projectId={projectId}
          dashboardId={dashboardId}
          dashboardTitle={dashboardTitle}
          publishedVersion={view.published_version}
          defaultRegion={plan?.region || null}
          memberRegion={memberRegion}
          regions={regions}
          onClose={() => setShareOpen(false)}
        />
      )}

      {view && canEdit && !chatOpen && (
        <button
          type="button"
          className="floating-chat-reopen"
          aria-label="Hiện khung chat AI"
          title="Hiện khung chat AI (Ctrl+B)"
          onClick={() => setChatOpen(true)}
        >
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1" aria-hidden="true">
            <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
          </svg>
          <span>Hiện khung chat</span>
        </button>
      )}
    </>
  );
}
