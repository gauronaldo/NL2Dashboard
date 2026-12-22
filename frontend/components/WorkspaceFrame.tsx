"use client";

import { useEffect, useRef, useState } from "react";
import { AnimatedIcon } from "@/components/AnimatedIcon";
import { ThemeToggle } from "@/components/ThemeToggle";

const NOTIF_READ_KEY = "nl2dashboard_notif_read_at";

const paths: Record<string, string> = {
  Projects: "M3 3h6v6H3z M13 3h6v6h-6z M3 13h6v6H3z M13 13h6v6h-6z",
  Dashboards: "M3 18V4h16v14z M7 14v-3 M11 14V7 M15 14V9",
  "Được chia sẻ": "M4 12v7a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-7 M16 6l-4-4-4 4 M12 2v13",
  "Nguồn dữ liệu": "M3 6c0-4 16-4 16 0s-16 4-16 0z M3 6v10c0 4 16 4 16 0V6 M3 11c0 4 16 4 16 0",
  "Thành viên": "M7 10a3 3 0 1 0 0-6 3 3 0 0 0 0 6z M2 19v-2a5 5 0 0 1 10 0v2 M15 4a3 3 0 0 1 0 6 M15 13a5 5 0 0 1 5 5",
  plus: "M11 4v14 M4 11h14",
  back: "M15 5l-7 6 7 6",
  overview: "M3 18V4h16v14z M7 14v-3 M11 14V7 M15 14V9",
  trace: "M8 7l-5 4 5 4 M14 7l5 4-5 4 M12 5l-2 12",
  history: "M12 6v6l4 2 M4 11a8 8 0 1 0 2.3-5.6L4 8 M4 4v4h4",
  chat: "M4 5h14v10H8l-4 3z",
  share: "M16 5a2 2 0 1 0 0-4 2 2 0 0 0 0 4z M6 13a2 2 0 1 0 0-4 2 2 0 0 0 0 4z M16 20a2 2 0 1 0 0-4 2 2 0 0 0 0 4z M7.8 12l6.4 3.5 M14.2 6.5L7.8 10",
  print: "M6 8V3h10v5 M6 15H4a2 2 0 0 1-2-2v-3a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v3a2 2 0 0 1-2 2h-2 M6 13h10v6H6z",
  logout: "M9 19H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4 M15 16l4-5-4-5 M19 11H8",
};

function Icon({ name, size = 15 }: { name: string; size?: number }) {
  return (
    <svg
      aria-hidden="true"
      width={size}
      height={size}
      viewBox="0 0 22 22"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinejoin="round"
      strokeLinecap="round"
    >
      <path d={paths[name] || paths.Dashboards} />
    </svg>
  );
}

export type WorkspaceNotification = {
  id: string;
  title: string;
  detail: string;
  kind: "share" | "schema" | "draft";
  timestamp: number;
  onAction?: () => void;
};

type Project = { id: string; name: string; role?: string; is_owner?: boolean };

type DashboardNavItem = { id: string; title: string; published?: boolean };
export type DashboardSection = "overview" | "trace" | "history";

type Props = {
  projects: Project[];
  selected: string;
  tab: string;
  tabs: string[];
  dashboards?: DashboardNavItem[];
  activeDashboardId?: string;
  onSelectDashboard?: (id: string) => void;
  dashboardSection?: DashboardSection;
  onDashboardSection?: (section: DashboardSection) => void;
  canEditDashboard?: boolean;
  unconfirmedSourcesCount?: number;
  sharedCount?: number;
  onCreate?: () => void;
  activeDashboardTitle?: string;
  onBackToDashboards?: () => void;
  userName: string;
  userEmail?: string;
  userRole?: string;
  userRegion?: string | null;
  canManageMembers?: boolean;
  notifications?: WorkspaceNotification[];
  agentActive?: boolean;
  onToggleAgent?: () => void;
  onQuickShare?: () => void;
  busy: boolean;
  onProject: (id: string) => void;
  onTab: (tab: string) => void;
  onLogout: () => void;
  contextActions?: React.ReactNode;
  children: React.ReactNode;
};

const ROLE_LABELS: Record<string, string> = {
  owner: "Chủ project",
  admin: "Admin",
  editor: "Editor",
  viewer: "Viewer",
};

export function WorkspaceFrame({
  projects,
  selected,
  tab,
  tabs,
  dashboards = [],
  activeDashboardId = "",
  dashboardSection = "overview",
  onDashboardSection,
  canEditDashboard = false,
  unconfirmedSourcesCount = 0,
  sharedCount = 0,
  onCreate,
  activeDashboardTitle,
  onBackToDashboards,
  userName,
  userEmail,
  userRole,
  userRegion,
  canManageMembers = false,
  notifications = [],
  agentActive = false,
  onToggleAgent,
  onQuickShare,
  busy,
  onProject,
  onTab,
  onLogout,
  contextActions,
  children,
}: Props) {
  const [openMenu, setOpenMenu] = useState<"project" | "notif" | "user" | null>(null);
  const [seenIds, setSeenIds] = useState<string[]>([]);
  const menuRootRef = useRef<HTMLDivElement>(null);
  const project = projects.find(item => item.id === selected);
  const notifStorageKey = userEmail ? `${NOTIF_READ_KEY}:${userEmail}` : NOTIF_READ_KEY;

  useEffect(() => {
    try {
      const rawSeen = window.localStorage.getItem(notifStorageKey);
      if (rawSeen) {
        const parsed = JSON.parse(rawSeen);
        if (Array.isArray(parsed)) {
          setSeenIds(parsed.filter((v): v is string => typeof v === "string"));
          return;
        }
      }
      setSeenIds([]);
    } catch {
      setSeenIds([]);
    }
  }, [notifStorageKey]);

  useEffect(() => {
    setOpenMenu(null);
  }, [selected, tab, activeDashboardTitle]);

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape" && openMenu) {
        setOpenMenu(null);
        return;
      }
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "b") {
        const tag = (event.target as HTMLElement | null)?.tagName;
        if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || (event.target as HTMLElement | null)?.isContentEditable) {
          return;
        }
        if (onToggleAgent) {
          event.preventDefault();
          onToggleAgent();
        }
      }
    }
    function onPointerDown(event: PointerEvent) {
      if (openMenu && menuRootRef.current && !menuRootRef.current.contains(event.target as Node)) {
        setOpenMenu(null);
      }
    }
    window.addEventListener("keydown", onKeyDown);
    window.addEventListener("pointerdown", onPointerDown);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      window.removeEventListener("pointerdown", onPointerDown);
    };
  }, [openMenu, onToggleAgent]);

  function saveSeenIds(next: string[]) {
    const capped = Array.from(new Set(next)).slice(-200);
    setSeenIds(capped);
    try {
      window.localStorage.setItem(notifStorageKey, JSON.stringify(capped));
    } catch {
      // Ignore storage errors.
    }
  }

  function markAllRead() {
    saveSeenIds([...seenIds, ...notifications.map(item => item.id)]);
  }

  function markRead(id: string) {
    if (!seenIds.includes(id)) saveSeenIds([...seenIds, id]);
  }

  const unreadCount = notifications.filter(item => !seenIds.includes(item.id)).length;
  const roleLabel = selected && userRole ? `${ROLE_LABELS[userRole] || userRole} · ${userRegion || "Toàn bộ dữ liệu"}` : "Workspace";

  const tier: "workspace" | "project" | "dashboard" = selected && activeDashboardId
    ? "dashboard"
    : selected
      ? "project"
      : "workspace";

  const crumbTitle = tier === "dashboard"
    ? (activeDashboardTitle || "Dashboard")
    : tier === "project"
      ? (tab === "Thành viên" ? "Thành viên & RLS" : tab)
      : (tab === "Được chia sẻ" ? "Dashboards được chia sẻ" : "Tất cả Projects");

  function visitProject(id: string) {
    setOpenMenu(null);
    onProject(id);
  }

  function visitTab(next: string) {
    setOpenMenu(null);
    onTab(next);
  }

  return (
    <div className="app-shell">
      <a className="skip-content" href="#workspace-main">Đến nội dung chính</a>

      {openMenu && (
        <div
          className="topbar-backdrop"
          aria-hidden="true"
          onClick={() => setOpenMenu(null)}
        />
      )}

      <div className="topbar-wrap" ref={menuRootRef}>
        <header className="workspace-topbar">
          <div className="topbar-left">
            <button
              type="button"
              className="brand-btn"
              disabled={busy}
              onClick={() => visitProject("")}
              aria-label="NL2Dashboard — Tất cả project"
            >
              <span className="brand-logo" aria-hidden="true">
                <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.3" strokeLinecap="round" strokeLinejoin="round">
                  <path d="M3 3v18h18" />
                  <path d="M7 14l4-4 4 3 5-6" />
                </svg>
              </span>
              <span>NL2Dashboard</span>
            </button>

            {selected && project && (
              <>
                <span className="crumb-slash" aria-hidden="true">/</span>
                <div className="topbar-popover-wrap">
                  <button
                    type="button"
                    className={`project-switcher ${openMenu === "project" ? "active" : ""}`}
                    aria-haspopup="menu"
                    aria-expanded={openMenu === "project"}
                    title="Chuyển nhanh Project"
                    disabled={busy}
                    onClick={() => setOpenMenu(prev => prev === "project" ? null : "project")}
                  >
                    <span className="proj-name">{project.name}</span>
                    <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
                      <path d="m6 9 6 6 6-6" />
                    </svg>
                  </button>

                  {openMenu === "project" && (
                    <div className="topbar-popover topbar-popover-left" role="menu" aria-label="Chuyển Project">
                      <div className="topbar-popover-head">
                        <strong>Chuyển Project</strong>
                        <button type="button" className="text-link" onClick={() => visitProject("")}>
                          Tất cả Projects
                        </button>
                      </div>
                      <div className="topbar-popover-list">
                        {projects.map(item => (
                          <button
                            key={item.id}
                            type="button"
                            role="menuitem"
                            className={`topbar-notif-item ${item.id === selected ? "unread" : ""}`}
                            onClick={() => visitProject(item.id)}
                          >
                            <strong>{item.name}</strong>
                            <small>{ROLE_LABELS[item.role || "viewer"] || item.role}</small>
                          </button>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              </>
            )}

            <span className="crumb-slash" aria-hidden="true">/</span>
            <span className="topbar-crumb-title" title={crumbTitle}>{crumbTitle}</span>
          </div>

          <div className="topbar-right">
            {contextActions}

            <div className="topbar-popover-wrap">
              <button
                type="button"
                className={`topbar-icon-btn ${openMenu === "notif" ? "active" : ""}`}
                aria-label={`Thông báo${unreadCount > 0 ? ` (${unreadCount} chưa đọc)` : ""}`}
                aria-expanded={openMenu === "notif"}
                title="Thông báo"
                onClick={() => setOpenMenu(prev => prev === "notif" ? null : "notif")}
              >
                <AnimatedIcon name="notification" size={16} autoplay={unreadCount > 0} loop={unreadCount > 0} />
                {unreadCount > 0 && <span className="topbar-badge">{unreadCount > 9 ? "9+" : unreadCount}</span>}
              </button>

              {openMenu === "notif" && (
                <div className="topbar-popover" role="dialog" aria-label="Thông báo workspace">
                  <div className="topbar-popover-head">
                    <strong>Thông báo ({notifications.length})</strong>
                    {unreadCount > 0 && (
                      <button type="button" className="text-link" onClick={markAllRead}>
                        Đánh dấu đã đọc
                      </button>
                    )}
                  </div>
                  {notifications.length > 0 ? (
                    <div className="topbar-popover-list">
                      {notifications.map(item => (
                        <button
                          key={item.id}
                          type="button"
                          className={`topbar-notif-item ${!seenIds.includes(item.id) ? "unread" : ""}`}
                          onClick={() => {
                            markRead(item.id);
                            setOpenMenu(null);
                            item.onAction?.();
                          }}
                        >
                          <strong>{item.title}</strong>
                          <small>{item.detail}</small>
                        </button>
                      ))}
                    </div>
                  ) : (
                    <p className="hint flush">Không có thông báo mới.</p>
                  )}
                </div>
              )}
            </div>

            <button
              type="button"
              className="topbar-icon-btn"
              aria-label={onQuickShare ? "Chia sẻ dashboard đang mở" : "Dashboards được chia sẻ"}
              title={onQuickShare ? "Chia sẻ dashboard đang mở" : "Dashboards được chia sẻ"}
              disabled={busy}
              onClick={() => {
                setOpenMenu(null);
                if (onQuickShare) onQuickShare();
                else visitTab("Được chia sẻ");
              }}
            >
              <Icon name="share" size={16} />
            </button>

            <ThemeToggle iconOnly />

            <div className="topbar-user-wrap">
              <button
                type="button"
                className={`topbar-user-btn ${openMenu === "user" ? "active" : ""}`}
                aria-haspopup="menu"
                aria-expanded={openMenu === "user"}
                onClick={() => setOpenMenu(prev => prev === "user" ? null : "user")}
              >
                <span className="workspace-avatar topbar-avatar" aria-hidden="true">
                  {userName.slice(0, 1).toUpperCase()}
                </span>
                <span className="topbar-user-meta">
                  <strong>{userName}</strong>
                  <small>{roleLabel}</small>
                </span>
                <AnimatedIcon name="chevronDown" size={14} rotated={openMenu === "user"} />
              </button>

              {openMenu === "user" && (
                <div className="topbar-user-dropdown" role="menu" aria-label="Tài khoản và quản lý người dùng">
                  <div className="topbar-dropdown-head">
                    <span className="workspace-avatar dropdown-avatar" aria-hidden="true">
                      {userName.slice(0, 1).toUpperCase()}
                      <span className="dropdown-avatar-dot" />
                    </span>
                    <div className="topbar-dropdown-identity">
                      <strong>{userName}</strong>
                      {userEmail && <small>{userEmail}</small>}
                    </div>
                  </div>

                  <button type="button" role="menuitem" onClick={() => visitProject("")}>
                    <span className="dropdown-item-icon"><Icon name="Projects" /></span>
                    <span>Tất cả Projects</span>
                  </button>

                  {selected && canManageMembers && (
                    <button type="button" role="menuitem" onClick={() => visitTab("Thành viên")}>
                      <span className="dropdown-item-icon"><Icon name="Thành viên" /></span>
                      <span>Quản lý thành viên &amp; RLS</span>
                    </button>
                  )}

                  <button type="button" role="menuitem" onClick={() => visitTab("Được chia sẻ")}>
                    <span className="dropdown-item-icon"><Icon name="Được chia sẻ" /></span>
                    <span>Dashboards được chia sẻ</span>
                  </button>

                  <div className="topbar-dropdown-divider" role="separator" />

                  <button
                    type="button"
                    role="menuitem"
                    className="danger-item"
                    disabled={busy}
                    onClick={() => {
                      setOpenMenu(null);
                      onLogout();
                    }}
                  >
                    <span className="dropdown-item-icon danger"><Icon name="logout" /></span>
                    <span>Đăng xuất</span>
                  </button>
                </div>
              )}
            </div>
          </div>
        </header>

        <nav className="workspace-subbar" aria-label="Điều hướng workspace">
          <div className="subbar-nav">
            {tier === "dashboard" ? (
              <>
                <button
                  type="button"
                  className="sub-tab"
                  disabled={busy}
                  onClick={() => onBackToDashboards?.()}
                >
                  <Icon name="back" size={14} />
                  <span>Dashboards</span>
                  <span className="nav-badge">{dashboards.length}</span>
                </button>
                <span className="subbar-divider" aria-hidden="true" />
                <button
                  type="button"
                  className="sub-tab"
                  disabled={busy}
                  aria-current={dashboardSection === "overview" ? "page" : undefined}
                  onClick={() => onDashboardSection?.("overview")}
                >
                  <Icon name="overview" size={14} />
                  <span>Tổng quan &amp; Biểu đồ</span>
                </button>
                {canEditDashboard && (
                  <button
                    type="button"
                    className="sub-tab"
                    disabled={busy}
                    aria-current={dashboardSection === "trace" ? "page" : undefined}
                    onClick={() => onDashboardSection?.("trace")}
                  >
                    <Icon name="trace" size={14} />
                    <span>SQL &amp; Trace</span>
                  </button>
                )}
                <button
                  type="button"
                  className="sub-tab"
                  disabled={busy}
                  aria-current={dashboardSection === "history" ? "page" : undefined}
                  onClick={() => onDashboardSection?.("history")}
                >
                  <Icon name="history" size={14} />
                  <span>Lịch sử phiên bản</span>
                </button>
                <span className="subbar-divider" aria-hidden="true" />
                {tabs.includes("Nguồn dữ liệu") && (
                  <button
                    type="button"
                    className="sub-tab"
                    disabled={busy}
                    onClick={() => {
                      onBackToDashboards?.();
                      visitTab("Nguồn dữ liệu");
                    }}
                  >
                    <Icon name="Nguồn dữ liệu" size={14} />
                    <span>Nguồn dữ liệu</span>
                    {unconfirmedSourcesCount > 0 && (
                      <span className="nav-badge warn">{unconfirmedSourcesCount}</span>
                    )}
                  </button>
                )}
                <button
                  type="button"
                  className="sub-tab"
                  disabled={busy}
                  onClick={() => {
                    onBackToDashboards?.();
                    visitTab("Được chia sẻ");
                  }}
                >
                  <Icon name="Được chia sẻ" size={14} />
                  <span>Được chia sẻ</span>
                  {sharedCount > 0 && <span className="nav-badge">{sharedCount}</span>}
                </button>
              </>
            ) : tier === "project" ? (
              <>
                <button
                  type="button"
                  className="sub-tab"
                  disabled={busy}
                  onClick={() => visitProject("")}
                >
                  <Icon name="back" size={14} />
                  <span>Projects</span>
                  <span className="nav-badge">{projects.length}</span>
                </button>
                <span className="subbar-divider" aria-hidden="true" />
                <button
                  type="button"
                  className="sub-tab"
                  disabled={busy}
                  aria-current={tab === "Dashboards" ? "page" : undefined}
                  onClick={() => visitTab("Dashboards")}
                >
                  <Icon name="Dashboards" size={14} />
                  <span>Dashboards</span>
                  <span className="nav-badge">{dashboards.length}</span>
                </button>
                {tabs.includes("Nguồn dữ liệu") && (
                  <button
                    type="button"
                    className="sub-tab"
                    disabled={busy}
                    aria-current={tab === "Nguồn dữ liệu" ? "page" : undefined}
                    onClick={() => visitTab("Nguồn dữ liệu")}
                  >
                    <Icon name="Nguồn dữ liệu" size={14} />
                    <span>Nguồn dữ liệu</span>
                    {unconfirmedSourcesCount > 0 && (
                      <span className="nav-badge warn">{unconfirmedSourcesCount}</span>
                    )}
                  </button>
                )}
                {tabs.includes("Được chia sẻ") && (
                  <button
                    type="button"
                    className="sub-tab"
                    disabled={busy}
                    aria-current={tab === "Được chia sẻ" ? "page" : undefined}
                    onClick={() => visitTab("Được chia sẻ")}
                  >
                    <Icon name="Được chia sẻ" size={14} />
                    <span>Được chia sẻ</span>
                    {sharedCount > 0 && <span className="nav-badge">{sharedCount}</span>}
                  </button>
                )}
              </>
            ) : (
              <>
                <button
                  type="button"
                  className="sub-tab"
                  disabled={busy}
                  aria-current={tab === "Projects" ? "page" : undefined}
                  onClick={() => visitTab("Projects")}
                >
                  <Icon name="Projects" size={14} />
                  <span>Projects</span>
                  <span className="nav-badge">{projects.length}</span>
                </button>
                <button
                  type="button"
                  className="sub-tab"
                  disabled={busy}
                  aria-current={tab === "Được chia sẻ" ? "page" : undefined}
                  onClick={() => visitTab("Được chia sẻ")}
                >
                  <Icon name="Được chia sẻ" size={14} />
                  <span>Được chia sẻ</span>
                  {sharedCount > 0 && <span className="nav-badge">{sharedCount}</span>}
                </button>
              </>
            )}
          </div>

          <div className="subbar-actions">
            {tier === "dashboard" && onToggleAgent && (
              <button
                type="button"
                className="subbar-ghost-btn"
                aria-pressed={agentActive}
                title="Ẩn hoặc hiện khung chat AI (Ctrl+B)"
                onClick={onToggleAgent}
              >
                <Icon name="chat" size={14} />
                <span>Khung chat</span>
                <span className={`chat-state-pill ${agentActive ? "" : "off"}`}>
                  {agentActive ? "Bật" : "Tắt"}
                </span>
              </button>
            )}
            {tier === "dashboard" && (
              <button
                type="button"
                className="subbar-ghost-btn"
                onClick={() => window.print()}
              >
                <Icon name="print" size={14} />
                <span>In / Lưu PDF</span>
              </button>
            )}
            {onCreate && (
              <button
                type="button"
                className="cta-btn compact-btn subbar-create-btn"
                disabled={busy}
                onClick={onCreate}
              >
                <Icon name="plus" size={14} />
                <span>New Dashboard</span>
              </button>
            )}
          </div>
        </nav>
      </div>

      <div className="workspace-content-shell">
        <main id="workspace-main" tabIndex={-1} className="workspace-main">
          {children}
        </main>
        <div id="workspace-modal-root" />
      </div>
    </div>
  );
}
