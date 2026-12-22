"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { AnimatedIcon } from "@/components/AnimatedIcon";
import { Dashboard } from "@/components/Dashboard";
import { buildSnapshotHtml } from "@/lib/snapshot";
import type { DashboardArtifact, SharedWithMeItem } from "@/lib/types";

export type SharedArtifactDetail = {
  share_id: string;
  project_name: string;
  scope_region: string | null;
  shared_by: string;
  shared_at: number;
  artifact: DashboardArtifact;
};

type Props = {
  items: SharedWithMeItem[];
  activeShared: SharedArtifactDetail | null;
  activeShareId: string | null;
  busy: boolean;
  onRefresh: () => void;
  onOpenItem: (shareId: string) => void;
  onClosePreview: () => void;
};

export function SharedWithMePanel({
  items,
  activeShared,
  activeShareId,
  busy,
  onRefresh,
  onOpenItem,
  onClosePreview,
}: Props) {
  const [search, setSearch] = useState("");
  const previewRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (activeShared && previewRef.current) {
      previewRef.current.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  }, [activeShared]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return items;
    return items.filter(item =>
      (item.dashboard_title || "").toLowerCase().includes(q) ||
      (item.project_name || "").toLowerCase().includes(q) ||
      (item.created_by || "").toLowerCase().includes(q) ||
      (item.scope_region || "toàn bộ").toLowerCase().includes(q),
    );
  }, [items, search]);

  return (
    <section className="panel dashboard-index">
      <div className="dashboard-list-heading">
        <div>
          <h2>
            Được chia sẻ với bạn <span className="count">{items.length}</span>
          </h2>
          <p className="hint flush">
            Bản chia sẻ giữ nguyên số liệu tại thời điểm phát hành và không kèm lịch sử chat.
          </p>
        </div>
        <button type="button" className="secondary compact-btn row" disabled={busy} onClick={onRefresh}>
          <AnimatedIcon name="refresh" size={14} autoplay={busy} loop={busy} />
          <span>Làm mới</span>
        </button>
      </div>

      {items.length > 0 && (
        <div className="members-toolbar">
          <input
            type="search"
            aria-label="Tìm bản chia sẻ"
            placeholder="Tìm theo tên dashboard, project, phạm vi hoặc người chia sẻ…"
            value={search}
            onChange={e => setSearch(e.target.value)}
          />
        </div>
      )}

      {!items.length ? (
        <p className="empty-note">Chưa có dashboard nào được chia sẻ với tài khoản này.</p>
      ) : filtered.length > 0 ? (
        <div className="shared-cards-grid">
          {filtered.map(item => {
            const isActive = activeShareId === item.id;
            return (
              <button
                key={item.id}
                type="button"
                className={`shared-card ${isActive ? "active" : ""}`}
                onClick={() => onOpenItem(item.id)}
              >
                <div className="row between">
                  <strong>{item.dashboard_title || "Dashboard"}</strong>
                  <span className="version-badge">v{item.artifact_version}</span>
                </div>
                <div className="member-badges">
                  <span className="member-badge">{item.project_name || "Project"}</span>
                  <span className="member-badge">Phạm vi: {item.scope_region || "Toàn bộ"}</span>
                </div>
                <small className="shared-card-by">Chia sẻ bởi {item.created_by}</small>
              </button>
            );
          })}
        </div>
      ) : (
        <div className="members-empty">
          <p className="hint flush">Không tìm thấy bản chia sẻ khớp từ khóa.</p>
          <button type="button" className="secondary compact-btn" onClick={() => setSearch("")}>
            Xóa tìm kiếm
          </button>
        </div>
      )}

      {activeShared && (
        <div ref={previewRef} className="panel shared-viewer-box">
          <div className="row between">
            <div>
              <span className="eyebrow">
                {activeShared.project_name} · {activeShared.scope_region || "Toàn bộ"} · Bản phát hành
              </span>
              <h3>
                {activeShared.artifact.title} (v{activeShared.artifact.version})
              </h3>
            </div>
            <div className="row">
              <button
                type="button"
                className="secondary compact-btn row"
                onClick={() => {
                  const url = URL.createObjectURL(
                    new Blob(
                      [buildSnapshotHtml(activeShared.artifact.output, activeShared.artifact.widgets)],
                      { type: "text/html;charset=utf-8" },
                    ),
                  );
                  const link = document.createElement("a");
                  link.href = url;
                  link.download = `${activeShared.artifact.title.toLowerCase().replace(/\s+/g, "-")}.html`;
                  link.click();
                  setTimeout(() => URL.revokeObjectURL(url), 1000);
                }}
              >
                <AnimatedIcon name="download" size={14} />
                <span>Xuất HTML</span>
              </button>
              <button type="button" className="secondary compact-btn" onClick={onClosePreview}>
                Đóng
              </button>
            </div>
          </div>
          <Dashboard output={activeShared.artifact.output} widgets={activeShared.artifact.widgets} />
        </div>
      )}
    </section>
  );
}
