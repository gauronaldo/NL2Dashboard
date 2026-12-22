"use client";

import { useMemo, useState } from "react";
import { AnimatedIcon } from "@/components/AnimatedIcon";

export type WorkspaceProject = {
  id: string;
  name: string;
  role: string;
  is_owner?: boolean;
  owner_email?: string;
  owner_name?: string;
  dashboard_count?: number;
  published_count?: number;
};

type RoleFilter = "all" | "owner" | "builder" | "viewer";

type Props = {
  projects: WorkspaceProject[];
  busy: boolean;
  onSelectProject: (id: string) => void;
  onCreateProject: (name: string) => Promise<boolean>;
  onDeleteProject?: (project: WorkspaceProject) => void;
};

const ROLE_LABELS: Record<string, string> = {
  owner: "Chủ project",
  admin: "Project Admin",
  editor: "Editor",
  viewer: "Viewer",
};

const PROJECT_SUGGESTIONS = [
  "Thị trường BĐS 2025",
  "Báo cáo Miền Trung",
  "Theo dõi đơn giá/m²",
];

export function ProjectsPanel({ projects, busy, onSelectProject, onCreateProject, onDeleteProject }: Props) {
  const [search, setSearch] = useState("");
  const [roleFilter, setRoleFilter] = useState<RoleFilter>("all");
  const [projectName, setProjectName] = useState("");

  const stats = useMemo(() => {
    const totalDashboards = projects.reduce((acc, p) => acc + (p.dashboard_count ?? 0), 0);
    const totalPublished = projects.reduce((acc, p) => acc + (p.published_count ?? 0), 0);
    const ownedCount = projects.filter(p => p.is_owner || p.role === "owner").length;
    return { total: projects.length, totalDashboards, totalPublished, ownedCount };
  }, [projects]);

  const filteredProjects = useMemo(() => {
    const q = search.trim().toLowerCase();
    return projects.filter(p => {
      if (roleFilter === "owner" && !p.is_owner && p.role !== "owner") return false;
      if (roleFilter === "builder" && !["owner", "admin", "editor"].includes(p.role)) return false;
      if (roleFilter === "viewer" && p.role !== "viewer") return false;
      if (!q) return true;
      return p.name.toLowerCase().includes(q) || (p.owner_name || "").toLowerCase().includes(q);
    });
  }, [projects, roleFilter, search]);

  return (
    <div className="projects-layout">
      <div className="projects-main">
        <div className="panel projects-list-panel">
          <div className="members-panel-head">
            <h1>Projects</h1>
            <p className="hint flush">Chọn project để phân tích dữ liệu, hoặc tạo project mới ở cột bên phải.</p>
          </div>

          <div className="members-summary" aria-label="Tổng quan projects">
            <div className="members-stat">
              <strong>{stats.total}</strong>
              <span>Tổng project</span>
            </div>
            <div className="members-stat">
              <strong>{stats.totalDashboards}</strong>
              <span>Tổng dashboard</span>
            </div>
            <div className="members-stat">
              <strong>{stats.totalPublished}</strong>
              <span>Đã phát hành</span>
            </div>
            <div className="members-stat">
              <strong>{stats.ownedCount}</strong>
              <span>Project sở hữu</span>
            </div>
          </div>

          {projects.length > 0 && (
            <div className="members-toolbar">
              <input
                type="search"
                aria-label="Tìm project"
                placeholder="Tìm project theo tên…"
                value={search}
                onChange={e => setSearch(e.target.value)}
              />
              <div className="members-filter-chips" role="group" aria-label="Lọc theo vai trò">
                {(
                  [
                    ["all", "Tất cả"],
                    ["owner", "Chủ project"],
                    ["builder", "Admin / Editor"],
                    ["viewer", "Viewer"],
                  ] as const
                ).map(([key, label]) => (
                  <button
                    key={key}
                    type="button"
                    className={`chip-btn ${roleFilter === key ? "active" : ""}`}
                    aria-pressed={roleFilter === key}
                    onClick={() => setRoleFilter(key)}
                  >
                    {label}
                  </button>
                ))}
              </div>
            </div>
          )}

          {filteredProjects.length > 0 ? (
            <div className="project-grid-v2">
              {filteredProjects.map(p => {
                const roleKey = ["owner", "admin", "editor", "viewer"].includes(p.role) ? p.role : "viewer";
                const totalDash = p.dashboard_count ?? 0;
                const publishedDash = p.published_count ?? 0;
                const pct = totalDash > 0 ? Math.min(100, Math.round((publishedDash / totalDash) * 100)) : 0;
                const canDelete = !!(p.is_owner || p.role === "owner") && !!onDeleteProject;
                return (
                  <article className="project-card-v2" key={p.id}>
                    <button
                      type="button"
                      className="project-card-v2-open"
                      disabled={busy}
                      onClick={() => onSelectProject(p.id)}
                    >
                      <div className="project-card-v2-head">
                        <span className={`member-avatar role-${roleKey}`} aria-hidden="true">
                          {p.name.slice(0, 1).toUpperCase()}
                        </span>
                        <div className="project-card-v2-title">
                          <h2>{p.name}</h2>
                          <span className={`member-badge role-${roleKey}`}>
                            {ROLE_LABELS[p.role] || p.role}{p.is_owner ? " · Sở hữu" : ""}
                          </span>
                        </div>
                      </div>
                      <div className="project-card-v2-foot">
                        <span>{totalDash} dashboard · {publishedDash} đã phát hành</span>
                        <div className="mini-progress" aria-hidden="true">
                          <span style={{ width: `${pct}%` }} />
                        </div>
                      </div>
                    </button>
                    <div className="project-card-v2-actions">
                      <button
                        type="button"
                        className="secondary compact-btn"
                        disabled={busy}
                        onClick={() => onSelectProject(p.id)}
                      >
                        Mở project
                      </button>
                      {canDelete && (
                        <button
                          type="button"
                          className="btn-danger-outline compact-btn"
                          disabled={busy}
                          onClick={() => onDeleteProject(p)}
                        >
                          Xóa
                        </button>
                      )}
                    </div>
                  </article>
                );
              })}
            </div>
          ) : (
            <div className="members-empty">
              <p className="hint flush">
                {projects.length === 0
                  ? "Chưa có project nào. Hãy tạo project đầu tiên ở cột bên phải."
                  : "Không có project nào khớp với tìm kiếm hiện tại."}
              </p>
              {projects.length > 0 && (
                <button
                  type="button"
                  className="secondary compact-btn"
                  onClick={() => {
                    setSearch("");
                    setRoleFilter("all");
                  }}
                >
                  Xóa bộ lọc
                </button>
              )}
            </div>
          )}
        </div>
      </div>

      <aside className="projects-sidebar" aria-label="Tạo project mới">
        <form
          className="panel auth-form member-form"
          onSubmit={e => {
            e.preventDefault();
            const trimmed = projectName.trim();
            if (!trimmed) return;
            void onCreateProject(trimmed).then(ok => {
              if (ok) setProjectName("");
            });
          }}
        >
          <h2>Tạo project mới</h2>
          <p className="hint flush">Mỗi project quản lý riêng nguồn dữ liệu, chỉ số và thành viên.</p>
          <label>
            Tên project
            <input
              name="name"
              required
              maxLength={120}
              value={projectName}
              onChange={e => setProjectName(e.target.value)}
              placeholder="Ví dụ: Thị trường BĐS 2025"
            />
          </label>
          <div className="quick-chips" aria-label="Gợi ý tên project">
            {PROJECT_SUGGESTIONS.map(sample => (
              <button
                key={sample}
                type="button"
                className="chip-btn"
                onClick={() => setProjectName(sample)}
              >
                {sample}
              </button>
            ))}
          </div>
          <button className="cta-btn row" disabled={busy || !projectName.trim()}>
            {busy && <AnimatedIcon name="loading" size={14} loop autoplay />}
            <span>{busy ? "Đang tạo…" : "Tạo và mở project"}</span>
          </button>
        </form>
      </aside>
    </div>
  );
}
