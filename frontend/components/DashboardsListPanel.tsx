"use client";

import { useEffect, useMemo, useState } from "react";
import { AnimatedIcon } from "@/components/AnimatedIcon";

export type WorkspaceDashboardSummary = {
  id: string;
  title: string;
  version: number;
  published: boolean;
  widget_count?: number;
  source_id: string | null;
  source_name: string;
};

type StatusFilter = "all" | "published" | "draft";
type ViewMode = "table" | "cards";

type Props = {
  dashboards: WorkspaceDashboardSummary[];
  canEdit: boolean;
  canApprove: boolean;
  hasConfirmedSource: boolean;
  showCreateDashboard: boolean;
  busy: boolean;
  query: string;
  onQueryChange: (value: string) => void;
  onQuickConnectSample: () => void;
  onOpenSources: () => void;
  onOpenCreateForm: () => void;
  onOpenDashboard: (id: string) => void;
  onShareDashboard: (item: { id: string; title: string; version: number }) => void;
  onDeleteDashboard?: (item: { id: string; title: string; version: number; published: boolean }) => void;
  createFormSlot?: React.ReactNode;
};

function buildPageItems(current: number, total: number): (number | "ellipsis")[] {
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

export function DashboardsListPanel({
  dashboards,
  canEdit,
  canApprove,
  hasConfirmedSource,
  showCreateDashboard,
  busy,
  query,
  onQueryChange,
  onQuickConnectSample,
  onOpenSources,
  onOpenCreateForm,
  onOpenDashboard,
  onShareDashboard,
  onDeleteDashboard,
  createFormSlot,
}: Props) {
  const [statusFilter, setStatusFilter] = useState<StatusFilter>("all");
  const [viewMode, setViewMode] = useState<ViewMode>("table");
  const [page, setPage] = useState(1);

  useEffect(() => {
    setPage(1);
  }, [query, statusFilter, viewMode]);

  const stats = useMemo(() => {
    const published = dashboards.filter(d => d.published).length;
    const draft = dashboards.length - published;
    const sourcesCount = new Set(dashboards.map(d => d.source_id || d.source_name).filter(Boolean)).size;
    return { total: dashboards.length, published, draft, sourcesCount };
  }, [dashboards]);

  const filtered = useMemo(() => {
    const needle = query.trim().toLocaleLowerCase("vi");
    return dashboards.filter(d => {
      if (statusFilter === "published" && !d.published) return false;
      if (statusFilter === "draft" && d.published) return false;
      if (!needle) return true;
      return (
        d.title.toLocaleLowerCase("vi").includes(needle) ||
        d.source_name.toLocaleLowerCase("vi").includes(needle)
      );
    });
  }, [dashboards, query, statusFilter]);

  const pageSize = viewMode === "cards" ? 6 : 8;
  const totalPages = Math.max(1, Math.ceil(filtered.length / pageSize));
  const safePage = Math.min(page, totalPages);
  const paginated = useMemo(
    () => filtered.slice((safePage - 1) * pageSize, safePage * pageSize),
    [filtered, safePage, pageSize],
  );
  const pageItems = useMemo(() => buildPageItems(safePage, totalPages), [safePage, totalPages]);

  function openItem(id: string) {
    onQueryChange("");
    onOpenDashboard(id);
  }

  return (
    <div className="dashboards-panel-stack">
      {canEdit && !hasConfirmedSource && (
        <div className="panel row between setup-callout">
          <div>
            <h3>Project chưa có nguồn dữ liệu</h3>
            <p className="hint flush">
              Dùng bộ dữ liệu bất động sản Việt Nam có sẵn, hoặc kết nối cơ sở dữ liệu PostgreSQL của bạn.
            </p>
          </div>
          <div className="row">
            <button className="row" disabled={busy} onClick={onQuickConnectSample}>
              {busy && <AnimatedIcon name="loading" size={14} loop autoplay />}
              <span>Dùng dữ liệu mẫu</span>
            </button>
            <button type="button" className="secondary" onClick={onOpenSources}>
              Kết nối PostgreSQL
            </button>
          </div>
        </div>
      )}

      {createFormSlot}

      <section className="panel dashboard-index">
        <div className="dashboard-list-heading">
          <div>
            <h2>
              Dashboards <span className="count">{dashboards.length}</span>
            </h2>
            <p className="hint flush">Mở lại hội thoại phân tích, kiểm tra trạng thái phát hành hoặc chia sẻ nhanh.</p>
          </div>
        </div>

        <div className="members-summary" aria-label="Tổng quan dashboards">
          <div className="members-stat">
            <strong>{stats.total}</strong>
            <span>Tổng dashboard</span>
          </div>
          <div className="members-stat">
            <strong>{stats.published}</strong>
            <span>Đã phát hành</span>
          </div>
          <div className="members-stat">
            <strong>{stats.draft}</strong>
            <span>Bản nháp</span>
          </div>
          <div className="members-stat">
            <strong>{stats.sourcesCount}</strong>
            <span>Nguồn đang dùng</span>
          </div>
        </div>

        {dashboards.length > 0 && (
          <div className="members-toolbar">
            <input
              type="search"
              aria-label="Tìm dashboard"
              placeholder="Tìm theo tên dashboard hoặc nguồn…"
              value={query}
              onChange={event => onQueryChange(event.target.value)}
            />
            <div className="members-filter-chips" role="group" aria-label="Lọc trạng thái dashboard">
              {(
                [
                  ["all", "Tất cả"],
                  ["published", "Đã phát hành"],
                  ["draft", "Bản nháp"],
                ] as const
              ).map(([key, label]) => (
                <button
                  key={key}
                  type="button"
                  className={`chip-btn ${statusFilter === key ? "active" : ""}`}
                  aria-pressed={statusFilter === key}
                  onClick={() => setStatusFilter(key)}
                >
                  {label}
                </button>
              ))}
            </div>
            <div className="view-mode-switch" role="group" aria-label="Chế độ hiển thị">
              <button
                type="button"
                className={`view-mode-switch-btn ${viewMode === "table" ? "active" : ""}`}
                aria-pressed={viewMode === "table"}
                onClick={() => setViewMode("table")}
              >
                Bảng
              </button>
              <button
                type="button"
                className={`view-mode-switch-btn ${viewMode === "cards" ? "active" : ""}`}
                aria-pressed={viewMode === "cards"}
                onClick={() => setViewMode("cards")}
              >
                Thẻ
              </button>
            </div>
          </div>
        )}

        {filtered.length > 0 ? (
          <>
            {viewMode === "cards" ? (
              <div className="dashboard-cards-grid">
                {paginated.map(d => (
                  <article className="dashboard-card" key={d.id}>
                    <div className="dashboard-card-top">
                      <h3 className="dashboard-card-title">{d.title}</h3>
                      <span className={d.published ? "published-status status-inline" : "draft-status status-inline"}>
                        {d.published && <AnimatedIcon name="checkmark" size={12} autoplay />}
                        <span>{d.published ? "Đã phát hành" : "Bản nháp"}</span>
                      </span>
                    </div>
                    <div className="member-badges">
                      <span className="member-badge">{d.source_name}</span>
                      <span className="member-badge">{d.widget_count ?? 1} widget</span>
                      <span className="member-badge">{d.version > 0 ? `v${d.version}` : "Chưa phát hành"}</span>
                    </div>
                    <div className="row between dashboard-card-foot">
                      <button
                        type="button"
                        className="secondary compact-btn"
                        onClick={() => openItem(d.id)}
                      >
                        Mở dashboard
                      </button>
                      <div className="row table-actions-cell">
                        {d.published && canApprove && (
                          <button
                            type="button"
                            className="secondary compact-btn"
                            onClick={() => onShareDashboard({ id: d.id, title: d.title, version: d.version })}
                          >
                            Chia sẻ
                          </button>
                        )}
                        {canEdit && onDeleteDashboard && (
                          <button
                            type="button"
                            className="btn-danger-outline compact-btn"
                            disabled={busy}
                            onClick={() => onDeleteDashboard(d)}
                          >
                            Xóa
                          </button>
                        )}
                      </div>
                    </div>
                  </article>
                ))}
              </div>
            ) : (
              <div className="dashboard-table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th scope="col">Tên dashboard</th>
                      <th scope="col">Nguồn</th>
                      <th scope="col">Widget</th>
                      <th scope="col">Phiên bản</th>
                      <th scope="col">Trạng thái</th>
                      <th scope="col">Thao tác</th>
                    </tr>
                  </thead>
                  <tbody>
                    {paginated.map(d => (
                      <tr key={d.id} className="clickable-row" onClick={() => openItem(d.id)}>
                        <td>
                          <button
                            type="button"
                            className="table-title-btn"
                            onClick={event => {
                              event.stopPropagation();
                              openItem(d.id);
                            }}
                          >
                            {d.title}
                          </button>
                        </td>
                        <td>{d.source_name}</td>
                        <td>{d.widget_count ?? 1}</td>
                        <td>{d.version > 0 ? `v${d.version}` : "—"}</td>
                        <td>
                          <span className={d.published ? "published-status status-inline" : "draft-status status-inline"}>
                            {d.published && <AnimatedIcon name="checkmark" size={12} autoplay />}
                            <span>{d.published ? "Đã phát hành" : "Bản nháp"}</span>
                          </span>
                        </td>
                        <td onClick={event => event.stopPropagation()}>
                          {(d.published && canApprove) || (canEdit && onDeleteDashboard) ? (
                            <div className="table-actions-cell">
                              {d.published && canApprove && (
                                <button
                                  type="button"
                                  className="secondary compact-btn"
                                  onClick={event => {
                                    event.stopPropagation();
                                    onShareDashboard({ id: d.id, title: d.title, version: d.version });
                                  }}
                                >
                                  Chia sẻ
                                </button>
                              )}
                              {canEdit && onDeleteDashboard && (
                                <button
                                  type="button"
                                  className="btn-danger-outline compact-btn"
                                  disabled={busy}
                                  onClick={event => {
                                    event.stopPropagation();
                                    onDeleteDashboard(d);
                                  }}
                                >
                                  Xóa
                                </button>
                              )}
                            </div>
                          ) : (
                            <span className="hint">—</span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            <nav className="pagination-bar" aria-label="Phân trang danh sách dashboard">
              <button
                type="button"
                className="pagination-btn"
                aria-label="Trang trước"
                disabled={safePage <= 1}
                onClick={() => setPage(p => Math.max(1, p - 1))}
              >
                ‹
              </button>
              {pageItems.map((item, idx) =>
                item === "ellipsis" ? (
                  <span key={`e-${idx}`} className="pagination-ellipsis" aria-hidden="true">
                    …
                  </span>
                ) : (
                  <button
                    key={item}
                    type="button"
                    className={`pagination-btn ${item === safePage ? "active" : ""}`}
                    aria-current={item === safePage ? "page" : undefined}
                    disabled={totalPages <= 1}
                    onClick={() => setPage(item)}
                  >
                    {item}
                  </button>
                ),
              )}
              <button
                type="button"
                className="pagination-btn"
                aria-label="Trang sau"
                disabled={safePage >= totalPages}
                onClick={() => setPage(p => Math.min(totalPages, p + 1))}
              >
                ›
              </button>
            </nav>
          </>
        ) : dashboards.length > 0 ? (
          <div className="members-empty">
            <p className="hint flush">Không tìm thấy dashboard phù hợp với bộ lọc.</p>
            <button
              type="button"
              className="secondary compact-btn"
              onClick={() => {
                onQueryChange("");
                setStatusFilter("all");
              }}
            >
              Xóa bộ lọc
            </button>
          </div>
        ) : (
          <p className="empty-note">
            {canEdit
              ? "Chưa có dashboard. Đặt câu hỏi ở khung phía trên để tạo dashboard đầu tiên."
              : "Chưa có dashboard nào được phát hành cho bạn."}
          </p>
        )}
      </section>
    </div>
  );
}
