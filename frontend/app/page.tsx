"use client";
import { useEffect, useState } from "react";
import { WorkspaceFrame, type DashboardSection, type WorkspaceNotification } from "@/components/WorkspaceFrame";
import { WorkspaceDashboard, type DashboardTurn, type OpeningTurn } from "@/components/WorkspaceDashboard";
import { NewDashboardForm, type WorkspaceSource as Source } from "@/components/NewDashboardForm";
import { SourceManager } from "@/components/SourceManager";
import { MembersPanel } from "@/components/MembersPanel";
import { ProjectsPanel, type WorkspaceProject as Project } from "@/components/ProjectsPanel";
import { DashboardsListPanel } from "@/components/DashboardsListPanel";
import { SharedWithMePanel, type SharedArtifactDetail } from "@/components/SharedWithMePanel";
import { ShareArtifactModal } from "@/components/ShareArtifactModal";
import { ConfirmDeleteModal } from "@/components/ConfirmDeleteModal";
import { AuthBackdrop, AuthBrandHero } from "@/components/AuthBackdrop";
import { ThemeToggle } from "@/components/ThemeToggle";
import { workspaceRequest as request } from "@/lib/workspace";
import type { Catalog, Output, SharedWithMeItem } from "@/lib/types";

type Member = { id?: string; email: string; name: string; role: string; approve: number; region: string | null };
type Detail = {
  project?: { id: string; name: string; owner_id?: string; owner_email?: string; owner_name?: string };
  membership: Member;
  dashboards: { id: string; title: string; version: number; published: boolean; widget_count?: number; source_id: string | null; source_name: string; updated_at?: number | null }[];
  members: Member[];
  available_regions?: string[];
  catalog: Catalog;
  source: { name: string; kind: string; semantic_version: number };
};
type SavedSession = { project: string; source: string; dashboard: string; tab: string };

function readSession(email: string): SavedSession | null {
  try { return JSON.parse(sessionStorage.getItem(`workspace:${email}`) || "null") as SavedSession | null; } catch { return null; }
}

export default function Workspace() {
  const [user, setUser] = useState<{ name: string; email: string } | null>(null);
  const [ready, setReady] = useState(false), [busy, setBusy] = useState(false), [error, setError] = useState("");
  const [register, setRegister] = useState(false), [projects, setProjects] = useState<Project[]>([]), [selected, setSelected] = useState("");
  const [authEmail, setAuthEmail] = useState("");
  const [authNotice, setAuthNotice] = useState("");
  const [emailDeliveryEnabled, setEmailDeliveryEnabled] = useState<boolean | null>(null);
  const [showCreateDashboard, setShowCreateDashboard] = useState(false);
  const [detail, setDetail] = useState<Detail | null>(null), [tab, setTab] = useState("Projects"), [dashboardId, setDashboardId] = useState("");
  const [query, setQuery] = useState("");
  const [sources, setSources] = useState<Source[]>([]), [sourceId, setSourceId] = useState("");
  const [loadedProject, setLoadedProject] = useState("");
  const [openingTurn, setOpeningTurn] = useState<OpeningTurn | null>(null);
  const [sharedList, setSharedList] = useState<SharedWithMeItem[]>([]);
  const [activeShared, setActiveShared] = useState<SharedArtifactDetail | null>(null);
  const [activeShareId, setActiveShareId] = useState<string | null>(null);
  const [listShareTarget, setListShareTarget] = useState<{ id: string; title: string; version: number } | null>(null);
  const [deleteProjectTarget, setDeleteProjectTarget] = useState<Project | null>(null);
  const [deleteDashboardTarget, setDeleteDashboardTarget] = useState<{ id: string; title: string } | null>(null);
  const [deleteModalError, setDeleteModalError] = useState("");
  const [dashboardChatOpen, setDashboardChatOpen] = useState(true);
  const [shareTriggerTick, setShareTriggerTick] = useState(0);
  const [dashboardFocus, setDashboardFocus] = useState<{ section: DashboardSection; tick: number } | null>(null);

  function openCreateForm() {
    setOpeningTurn(null);
    setDashboardId("");
    setShowCreateDashboard(true);
    setTab("Dashboards");
    requestAnimationFrame(() => document.getElementById("new-dashboard-name")?.focus());
  }
  function openConversation(id: string) {
    const conversation = detail?.dashboards.find(item => item.id === id);
    if (!conversation) return;
    if (id !== dashboardId) {
      setOpeningTurn(null);
      setDashboardFocus(null);
    }
    setDashboardId(id);
    setShowCreateDashboard(false);
    setSourceId(conversation.source_id || "");
    setTab("Dashboards");
  }
  const selectedSource = sources.find(source => source.id === sourceId);
  const canEdit = detail && detail.membership.role !== "viewer";
  const canApprove = detail && (detail.membership.role === "owner" || detail.membership.role === "admin" || (detail.membership.role === "editor" && !!detail.membership.approve));
  const canManageMembers = detail && (detail.membership.role === "owner" || detail.membership.role === "admin");
  const isOwner = detail && detail.membership.role === "owner";

  async function perform(fn: () => Promise<void>) { setBusy(true); setError(""); try { await fn(); } catch (e) { setError((e as Error).message); } finally { setBusy(false); } }
  async function refreshProjects() { setProjects(await request<Project[]>("/projects")); }
  async function refreshDetail() { if (selected) setDetail(await request<Detail>(`/projects/${selected}`)); }
  async function refreshShared() { setSharedList(await request<SharedWithMeItem[]>("/shared-with-me")); }

  async function quickConnectRealEstateV2() {
    if (!selected) return;
    const src = await request<{ id: string }>(`/projects/${selected}/sources/real_estate_v2`, "POST");
    const sem = await request<{ revision: number }>(`/projects/${selected}/sources/${src.id}/semantic`);
    await request(`/projects/${selected}/sources/${src.id}/semantic/confirm`, "POST", { revision: sem.revision });
    const nextSources = await request<Source[]>(`/projects/${selected}/sources`);
    setSources(nextSources);
    setSourceId(src.id);
    setShowCreateDashboard(true);
    await refreshDetail();
  }

  async function startDashboard(question: string, metricId?: string, customTitle?: string) {
    if (!selectedSource?.can_create || !selectedSource.confirmed_version || loadedProject !== selected) return;
    const dashboards = `/projects/${selected}/dashboards`;
    const dashboard = await request<{ id: string }>(dashboards, "POST", {
      name: (customTitle || question).slice(0, 120),
      source_id: selectedSource.id,
    });
    try {
      const result = await request<DashboardTurn>(
        `${dashboards}/${dashboard.id}/messages`, "POST",
        { text: question, expected_version: 0, metric_id: metricId },
      );
      if (result.status === "error") throw new Error(result.error?.message || "Không thể tạo bản xem trước.");
      if (result.status === "preview") {
        const pinned = await request<{ version?: number }>(`${dashboards}/${dashboard.id}/widgets`, "POST", {
          title: result.plan?.title || result.metric_definition?.label || customTitle || question.slice(0, 80),
          col_span: 1,
        });
        setOpeningTurn({
          id: dashboard.id,
          question,
          preview: { ...result, version: pinned.version ?? result.version },
        });
      } else {
        setOpeningTurn({ id: dashboard.id, question, clarification: result.clarification });
      }
    } catch (cause) {
      setOpeningTurn({ id: dashboard.id, question, error: (cause as Error).message });
    } finally {
      setDashboardId(dashboard.id);
      setShowCreateDashboard(false);
      await refreshDetail();
    }
  }

  async function startMultiDashboard(title: string, metricIds: string[], customQuestion?: string) {
    if (!selectedSource?.can_create || !selectedSource.confirmed_version || loadedProject !== selected || !metricIds.length) return;
    const dashboards = `/projects/${selected}/dashboards`;
    const dashboard = await request<{ id: string }>(dashboards, "POST", {
      name: title.slice(0, 120),
      source_id: selectedSource.id,
    });
    let expectedVersion = 0;
    let lastPreview: Output | undefined;
    let firstLabel = title;
    try {
      for (const metricId of metricIds) {
        const metricObj = selectedSource.metrics.find(m => m.id === metricId);
        const prompt = (metricIds.length === 1 && customQuestion) ? customQuestion : (metricObj?.label || metricId);
        if (firstLabel === title) firstLabel = prompt;
        const result = await request<DashboardTurn>(
          `${dashboards}/${dashboard.id}/messages`,
          "POST",
          { text: prompt, expected_version: expectedVersion, metric_id: metricId },
        );
        if (result.status === "error") {
          throw new Error(result.error?.message || `Không thể thêm chỉ số ${prompt}.`);
        }
        if (result.status === "preview") {
          expectedVersion = result.version ?? expectedVersion;
          const pinned = await request<{ version?: number }>(`${dashboards}/${dashboard.id}/widgets`, "POST", {
            title: metricObj?.label,
            col_span: 1,
          });
          expectedVersion = pinned.version ?? expectedVersion;
          lastPreview = { ...result, version: expectedVersion };
        }
      }
      if (lastPreview) {
        setOpeningTurn({ id: dashboard.id, question: firstLabel, preview: lastPreview });
      }
    } catch (cause) {
      setOpeningTurn({ id: dashboard.id, question: firstLabel, error: (cause as Error).message });
    } finally {
      setDashboardFocus(null);
      setDashboardId(dashboard.id);
      setShowCreateDashboard(false);
      await refreshDetail();
    }
  }

  function deleteDashboard() {
    const dashboard = detail?.dashboards.find(item => item.id === dashboardId);
    if (!dashboard) return;
    setDeleteModalError("");
    setDeleteDashboardTarget({ id: dashboard.id, title: dashboard.title });
  }

  async function confirmDeleteDashboard() {
    if (!deleteDashboardTarget || !selected) return;
    setBusy(true);
    setDeleteModalError("");
    try {
      await request(`/projects/${selected}/dashboards/${deleteDashboardTarget.id}`, "DELETE");
      if (dashboardId === deleteDashboardTarget.id) {
        setDashboardId("");
        setDashboardFocus(null);
      }
      setDeleteDashboardTarget(null);
      await refreshDetail();
      await refreshProjects();
    } catch (cause) {
      setDeleteModalError((cause as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function confirmDeleteProject(confirmName: string) {
    if (!deleteProjectTarget) return;
    setBusy(true);
    setDeleteModalError("");
    try {
      await request(`/projects/${deleteProjectTarget.id}/delete`, "POST", { confirm_name: confirmName });
      if (selected === deleteProjectTarget.id) {
        setSelected("");
        setDetail(null);
        setDashboardId("");
        setDashboardFocus(null);
        setTab("Projects");
      }
      setDeleteProjectTarget(null);
      await refreshProjects();
    } catch (cause) {
      setDeleteModalError((cause as Error).message);
    } finally {
      setBusy(false);
    }
  }
  async function deleteSourceHistory() {
    const affected = detail?.dashboards.filter(item => item.source_id === (sourceId || null)) || [];
    const name = sources.find(source => source.id === sourceId)?.name || "nguồn hiện tại";
    if (!affected.length || !window.confirm(`Xóa ${affected.length} dashboard của nguồn “${name}” trong project này?`)) return;
    await perform(async () => {
      await request(`/projects/${selected}/dashboards/delete-history`, "POST", { source_id: sourceId || null, dashboard_ids: affected.map(item => item.id) });
      if (affected.some(item => item.id === dashboardId)) setDashboardId("");
      await refreshDetail();
    });
  }

  useEffect(() => {
    request<{ name: string; email: string }>("/me").then(async u => {
      const items = await request<Project[]>("/projects");
      setUser(u);
      setProjects(items);
      const saved = readSession(u.email);
      if (saved && items.some(item => item.id === saved.project)) setSelected(saved.project);
    }).catch(() => {}).finally(() => setReady(true));
  }, []);

  useEffect(() => {
    let active = true;
    setDetail(null); setLoadedProject(""); setQuery(""); setDashboardId(""); setSourceId(""); setShowCreateDashboard(false);
    setTab(selected ? "Dashboards" : "Projects");
    if (selected && user) {
      setBusy(true); setError("");
      request<Detail>(`/projects/${selected}`).then(data => {
        if (!active) return;
        const saved = readSession(user.email);
        const restore = saved?.project === selected ? saved : null;
        const allowedTabs = data.membership.role === "viewer"
          ? ["Dashboards", "Được chia sẻ"]
          : ["Dashboards", "Được chia sẻ", "Nguồn dữ liệu", ...(["owner", "admin"].includes(data.membership.role) ? ["Thành viên"] : [])];
        const dashboard = restore && data.dashboards.find(item => item.id === restore.dashboard);
        setDetail(data);
        setDashboardId(dashboard?.id || "");
        setSourceId(restore?.source || dashboard?.source_id || "");
        const restoredTab = restore?.tab === "Tổng quan" ? "Dashboards" : restore?.tab === "Nguồn & Semantic" ? "Nguồn dữ liệu" : restore?.tab;
        setTab(restoredTab && allowedTabs.includes(restoredTab) ? restoredTab : "Dashboards");
        setLoadedProject(selected);
      }).catch(err => { if (active) setError(err.message); }).finally(() => { if (active) setBusy(false); });
    }
    return () => { active = false; };
  }, [selected, user]);

  useEffect(() => {
    if (user && selected && loadedProject === selected) {
      sessionStorage.setItem(`workspace:${user.email}`, JSON.stringify({ project: selected, source: sourceId, dashboard: dashboardId, tab }));
    }
  }, [user, selected, loadedProject, sourceId, dashboardId, tab]);

  useEffect(() => {
    let active = true;
    setSources([]);
    if (selected && loadedProject === selected && detail?.membership.role && detail.membership.role !== "viewer") {
      request<Source[]>(`/projects/${selected}/sources`).then(items => {
        if (active) setSources(items);
      }).catch(() => { if (active) setSources([]); });
    }
    return () => { active = false; };
  }, [selected, loadedProject, detail?.membership.role, tab]);

  useEffect(() => {
    if (user) {
      void refreshShared().catch(() => {});
    }
  }, [user, tab]);

  useEffect(() => {
    if (user || emailDeliveryEnabled !== null) return;
    request<{ email_delivery_enabled: boolean }>("/account/capabilities")
      .then(res => setEmailDeliveryEnabled(res.email_delivery_enabled))
      .catch(() => setEmailDeliveryEnabled(true));
  }, [user, emailDeliveryEnabled]);

  if (!ready) return <main role="status">Đang mở workspace…</main>;
  if (!user) {
    function requestEmailAction(endpoint: string, notice: string) {
      const email = authEmail.trim();
      if (!email) {
        setError("Nhập email để yêu cầu liên kết.");
        return;
      }
      void perform(async () => {
        await request(endpoint, "POST", { email });
        setAuthNotice(notice);
      });
    }

    return (
      <section className="auth-screen" aria-label="Màn hình đăng nhập NL2Dashboard">
        <AuthBackdrop />
        <div className="auth-floating-bar">
          <ThemeToggle pill />
        </div>

        <div className="auth-center-stack">
          <AuthBrandHero />

          <div className="auth-card">
            <h2 className="auth-card-title">{register ? "Tạo tài khoản" : "Đăng nhập"}</h2>

            <form
              className="auth-card-form"
              onSubmit={e => {
                e.preventDefault();
                const form = new FormData(e.currentTarget);
                void perform(async () => {
                  const result = await request<{ name: string; email: string } | { email_verification_required: true }>(
                    `/auth/${register ? "register" : "login"}`,
                    "POST",
                    Object.fromEntries(form),
                  );
                  if ("email_verification_required" in result) {
                    setAuthNotice("Kiểm tra email để xác minh tài khoản, sau đó đăng nhập.");
                    setRegister(false);
                    return;
                  }
                  setUser(result);
                  await refreshProjects();
                });
              }}
            >
              {register && (
                <div className="auth-field">
                  <label htmlFor="auth-name">Tên hiển thị</label>
                  <input id="auth-name" name="name" required maxLength={100} placeholder="Nguyễn Phú Nam" />
                </div>
              )}

              <div className="auth-field">
                <label htmlFor="auth-email">Email</label>
                <input
                  id="auth-email"
                  name="email"
                  type="email"
                  required
                  autoComplete="username"
                  placeholder="name@company.com"
                  value={authEmail}
                  onChange={e => setAuthEmail(e.target.value)}
                />
              </div>

              <div className="auth-field">
                <div className="row between">
                  <label htmlFor="auth-password">Mật khẩu</label>
                  {!register && (
                    <button
                      type="button"
                      className="text-link auth-inline-link"
                      disabled={busy || emailDeliveryEnabled === false}
                      title={emailDeliveryEnabled === false ? "Máy chủ chưa cấu hình SMTP gửi email" : undefined}
                      onClick={() =>
                        requestEmailAction(
                          "/account/request-password-reset",
                          "Nếu tài khoản tồn tại, liên kết đặt lại mật khẩu sẽ được gửi qua email.",
                        )
                      }
                    >
                      Quên mật khẩu?
                    </button>
                  )}
                </div>
                <input
                  id="auth-password"
                  name="password"
                  type="password"
                  minLength={10}
                  maxLength={200}
                  required
                  autoComplete={register ? "new-password" : "current-password"}
                />
                <small className="hint">Tối thiểu 10 ký tự.</small>
              </div>

              {error && <p className="error" role="alert">{error}</p>}
              {authNotice && <p className="auth-notice" role="status">{authNotice}</p>}

              <button type="submit" className="cta-btn auth-submit-btn" disabled={busy}>
                <span>{busy ? "Đang xử lý…" : register ? "Tạo tài khoản" : "Đăng nhập vào Workspace"}</span>
                {!busy && (
                  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                    <path d="M5 12h14" />
                    <path d="m12 5 7 7-7 7" />
                  </svg>
                )}
              </button>
            </form>

            <div className="auth-card-footer">
              <div className="row between wrap">
                <span className="hint">{register ? "Đã có tài khoản?" : "Chưa có tài khoản?"}</span>
                <button
                  type="button"
                  className="text-link"
                  onClick={() => {
                    setRegister(!register);
                    setError("");
                  }}
                >
                  {register ? "Đăng nhập →" : "Chuyển sang Đăng ký →"}
                </button>
              </div>
              {!register && emailDeliveryEnabled !== false && (
                <div className="row end">
                  <button
                    type="button"
                    className="text-link auth-inline-link"
                    disabled={busy}
                    onClick={() =>
                      requestEmailAction(
                        "/account/request-verification",
                        "Nếu tài khoản cần xác minh, liên kết sẽ được gửi qua email.",
                      )
                    }
                  >
                    Gửi lại email xác minh
                  </button>
                </div>
              )}
              {!register && emailDeliveryEnabled === false && (
                <small className="hint">Chức năng gửi email đặt lại mật khẩu / xác minh chưa được cấu hình SMTP trên máy chủ này.</small>
              )}
            </div>
          </div>

          <div className="auth-footer-trust">
            <span><span className="auth-trust-dot trust-bright" />PostgreSQL Read-Only Guard</span>
            <span><span className="auth-trust-dot trust-brand" />HITL Approval</span>
            <span><span className="auth-trust-dot trust-success" />100% Numerical Faithfulness</span>
          </div>
        </div>
      </section>
    );
  }

  const tabs = selected
    ? ["Dashboards", "Được chia sẻ", ...(canEdit ? ["Nguồn dữ liệu"] : []), ...(canManageMembers ? ["Thành viên"] : [])]
    : ["Projects", "Được chia sẻ"];

  const activeDashboard = detail?.dashboards.find(d => d.id === dashboardId);
  const activeDashboardSource = activeDashboard?.source_id
    ? sources.find(s => s.id === activeDashboard.source_id)
    : undefined;
  const activeMetrics: Catalog["metrics"] = activeDashboard?.source_id
    ? Object.fromEntries(
        (activeDashboardSource?.metrics || []).map(m => [
          m.id,
          { label: m.label, unit: m.unit || "", definition: "", formula: "", lineage: [] },
        ]),
      )
    : detail?.catalog.metrics || {};
  const availableRegions = detail?.available_regions?.length
    ? detail.available_regions
    : (selectedSource?.regions?.length ? selectedSource.regions : []);
  const hasConfirmedSource = sources.some(s => s.can_create && !!s.confirmed_version);

  const sharedView = (
    <SharedWithMePanel
      items={sharedList}
      activeShared={activeShared}
      activeShareId={activeShareId}
      busy={busy}
      onRefresh={() => void perform(refreshShared)}
      onOpenItem={shareId => {
        void perform(async () => {
          const loaded = await request<SharedArtifactDetail>(`/shared-with-me/${shareId}`);
          setActiveShareId(shareId);
          setActiveShared(loaded);
        });
      }}
      onClosePreview={() => {
        setActiveShareId(null);
        setActiveShared(null);
      }}
    />
  );

  const notifications: WorkspaceNotification[] = [
    ...[...sharedList]
      .sort((a, b) => (b.created_at || 0) - (a.created_at || 0))
      .map(item => ({
        id: `share-${item.id}`,
        kind: "share" as const,
        title: `Được chia sẻ: ${item.dashboard_title || "Dashboard"} (v${item.artifact_version})`,
        detail: `${item.project_name || "Project"} · bởi ${item.created_by}`,
        timestamp: (item.created_at || 0) * 1000,
        onAction: () => {
          setActiveShared(null);
          setDashboardId("");
          setTab("Được chia sẻ");
        },
      })),
    ...sources.filter(s => s.can_create && !s.confirmed_version).map(s => ({
      id: `schema-${s.id}-unconfirmed`,
      kind: "schema" as const,
      title: `Schema nguồn chưa xác nhận: ${s.name}`,
      detail: "Vào Nguồn dữ liệu để kiểm tra và xác nhận schema",
      timestamp: (s.created_at || 0) * 1000,
      onAction: () => {
        setSourceId(s.id);
        setDashboardId("");
        setTab("Nguồn dữ liệu");
      },
    })),
    ...(detail?.dashboards
      .filter(d => !d.published)
      .slice()
      .reverse()
      .map(d => ({
        id: `draft-${d.id}-v${d.version}`,
        kind: "draft" as const,
        title: `Bản nháp chưa phát hành: ${d.title}`,
        detail: `v${d.version} · Bấm để mở kiểm tra & phát hành`,
        timestamp: (d.updated_at || 0) * 1000,
        onAction: () => openConversation(d.id),
      })) || []),
  ];

  return (
    <WorkspaceFrame
      projects={projects}
      selected={selected}
      tab={tab}
      tabs={tabs}
      dashboards={detail?.dashboards || []}
      activeDashboardId={dashboardId}
      onSelectDashboard={id => { setQuery(""); openConversation(id); }}
      dashboardSection={dashboardFocus?.section || "overview"}
      onDashboardSection={section => setDashboardFocus(prev => ({ section, tick: (prev?.tick ?? 0) + 1 }))}
      canEditDashboard={!!canEdit}
      unconfirmedSourcesCount={sources.filter(s => s.can_create && !s.confirmed_version).length}
      sharedCount={sharedList.length}
      onCreate={canEdit ? openCreateForm : undefined}
      activeDashboardTitle={activeDashboard?.title}
      onBackToDashboards={() => { setDashboardId(""); setDashboardFocus(null); setShowCreateDashboard(false); }}
      userName={user.name}
      userEmail={user.email}
      userRole={detail?.membership.role}
      userRegion={detail?.membership.region}
      canManageMembers={!!canManageMembers}
      notifications={notifications}
      agentActive={!!dashboardId && !!canEdit && dashboardChatOpen}
      onToggleAgent={dashboardId && canEdit ? () => setDashboardChatOpen(v => !v) : undefined}
      onQuickShare={dashboardId && canApprove ? () => setShareTriggerTick(t => t + 1) : undefined}
      busy={busy}
      onProject={id => { setDashboardId(""); setDashboardFocus(null); setActiveShared(null); setActiveShareId(null); setListShareTarget(null); setSelected(id); setTab(id ? "Dashboards" : "Projects"); }}
      onTab={item => {
        setQuery("");
        setActiveShared(null);
        setActiveShareId(null);
        setListShareTarget(null);
        setShowCreateDashboard(false);
        if (item !== "Dashboards") {
          setDashboardId("");
          setDashboardFocus(null);
        }
        setTab(item);
      }}
      onLogout={() => void perform(async () => { await request("/logout", "POST"); setUser(null); setSelected(""); setProjects([]); setSharedList([]); })}
    >
      {error && <p className="error" role="alert">{error}</p>}

      <div
        key={!selected ? (tab === "Được chia sẻ" ? "shared" : "projects") : dashboardId ? `dash:${selected}:${dashboardId}` : `tab:${selected}:${tab}`}
        className="view-transition-stage"
      >
      {!selected ? (
        tab === "Được chia sẻ" ? sharedView : (
          <ProjectsPanel
            projects={projects}
            busy={busy}
            onSelectProject={id => setSelected(id)}
            onCreateProject={async name => {
              let ok = false;
              await perform(async () => {
                const p = await request<{ id: string }>("/projects", "POST", { name });
                await refreshProjects();
                setSelected(p.id);
                ok = true;
              });
              return ok;
            }}
            onDeleteProject={project => {
              setDeleteModalError("");
              setDeleteProjectTarget(project);
            }}
          />
        )
      ) : (
        <section className="project-content">
          {detail && (
            <>
              {tab === "Được chia sẻ" && sharedView}

              {tab === "Nguồn dữ liệu" && canEdit && (
                <SourceManager
                  key={`${selected}:source`}
                  projectId={selected}
                  initialSourceId={sourceId}
                  mode="source"
                  onSourceChange={setSourceId}
                  onConfirmed={async id => { setSources(await request<Source[]>(`/projects/${selected}/sources`)); setSourceId(id); setTab("Dashboards"); setShowCreateDashboard(true); }}
                />
              )}

              {tab === "Thành viên" && canManageMembers && (
                <MembersPanel
                  projectName={detail.project?.name || ""}
                  members={detail.members}
                  availableRegions={availableRegions}
                  isOwner={!!isOwner}
                  busy={busy}
                  onSaveMember={async payload => {
                    let ok = false;
                    await perform(async () => {
                      await request(`/projects/${selected}/members`, "PUT", payload);
                      await refreshDetail();
                      ok = true;
                    });
                    return ok;
                  }}
                  onDeleteMember={async email => {
                    let ok = false;
                    await perform(async () => {
                      await request(`/projects/${selected}/members/${encodeURIComponent(email)}`, "DELETE");
                      await refreshDetail();
                      ok = true;
                    });
                    return ok;
                  }}
                  onTransferOwnership={async payload => {
                    let ok = false;
                    await perform(async () => {
                      await request(`/projects/${selected}/transfer-ownership`, "POST", payload);
                      await refreshProjects();
                      await refreshDetail();
                      ok = true;
                    });
                    return ok;
                  }}
                />
              )}

              {tab === "Dashboards" && (
                <>
                  {!dashboardId && (
                    <DashboardsListPanel
                      dashboards={detail.dashboards}
                      canEdit={!!canEdit}
                      canApprove={!!canApprove}
                      hasConfirmedSource={hasConfirmedSource}
                      showCreateDashboard={showCreateDashboard}
                      busy={busy}
                      query={query}
                      onQueryChange={setQuery}
                      onQuickConnectSample={() => void perform(quickConnectRealEstateV2)}
                      onOpenSources={() => setTab("Nguồn dữ liệu")}
                      onOpenCreateForm={openCreateForm}
                      onOpenDashboard={openConversation}
                      onShareDashboard={item => setListShareTarget(item)}
                      onDeleteDashboard={item => {
                        setDeleteModalError("");
                        setDeleteDashboardTarget({ id: item.id, title: item.title });
                      }}
                      createFormSlot={
                        canEdit && (showCreateDashboard || (hasConfirmedSource && !detail.dashboards.length)) ? (
                          <NewDashboardForm
                            key={`${selected}/${sourceId}/${selectedSource?.confirmed_version ?? ""}`}
                            busy={busy}
                            sources={sources}
                            sourceId={sourceId}
                            hasHistory={!!sourceId && detail.dashboards.some(item => item.source_id === sourceId)}
                            onSource={setSourceId}
                            onConnect={() => setTab("Nguồn dữ liệu")}
                            onDeleteHistory={() => void deleteSourceHistory()}
                            onCreate={(question, metricId, title) => void perform(() => startDashboard(question, metricId, title))}
                            onCreateMulti={(title, metricIds, question) => void perform(() => startMultiDashboard(title, metricIds, question))}
                            onCancel={detail.dashboards.length > 0 ? () => setShowCreateDashboard(false) : undefined}
                          />
                        ) : undefined
                      }
                    />
                  )}

                  {dashboardId && (
                    <WorkspaceDashboard
                      key={`${selected}/${dashboardId}`}
                      projectId={selected}
                      dashboardId={dashboardId}
                      dashboardTitle={activeDashboard?.title || "Dashboard"}
                      path={`/projects/${selected}/dashboards/${dashboardId}`}
                      openingTurn={openingTurn?.id === dashboardId ? openingTurn : null}
                      onConsumeOpeningTurn={() => setOpeningTurn(null)}
                      canEdit={!!canEdit}
                      canApprove={!!canApprove}
                      memberRegion={detail.membership.region}
                      regions={availableRegions}
                      metrics={activeMetrics}
                      onBack={() => { setDashboardId(""); setShowCreateDashboard(false); }}
                      onOpenSources={canEdit ? () => { setDashboardId(""); setDashboardFocus(null); setTab("Nguồn dữ liệu"); } : undefined}
                      onDelete={() => void deleteDashboard()}
                      onChange={refreshDetail}
                      chatOpen={dashboardChatOpen}
                      onChatOpenChange={setDashboardChatOpen}
                      shareTriggerTick={shareTriggerTick}
                      focusSection={dashboardFocus}
                    />
                  )}
                  {listShareTarget && (
                    <ShareArtifactModal
                      projectId={selected}
                      dashboardId={listShareTarget.id}
                      dashboardTitle={listShareTarget.title}
                      publishedVersion={listShareTarget.version}
                      defaultRegion={null}
                      memberRegion={detail.membership.region}
                      regions={availableRegions}
                      onClose={() => setListShareTarget(null)}
                    />
                  )}
                </>
              )}
            </>
          )}
        </section>
      )}
      </div>

      {deleteProjectTarget && (
        <ConfirmDeleteModal
          title="Xóa project"
          itemName={deleteProjectTarget.name}
          description="Toàn bộ dashboard, lịch sử chat, nguồn dữ liệu, thành viên và liên kết chia sẻ thuộc project này sẽ bị xóa và không thể khôi phục."
          confirmLabel="Xóa project"
          requireExactName
          busy={busy}
          error={deleteModalError}
          onCancel={() => {
            setDeleteProjectTarget(null);
            setDeleteModalError("");
          }}
          onConfirm={confirmName => void confirmDeleteProject(confirmName)}
        />
      )}

      {deleteDashboardTarget && (
        <ConfirmDeleteModal
          title="Xóa dashboard"
          itemName={deleteDashboardTarget.title}
          description="Toàn bộ lịch sử chat, bản nháp, các phiên bản đã phát hành và liên kết chia sẻ của dashboard này sẽ bị xóa vĩnh viễn."
          confirmLabel="Xóa dashboard"
          busy={busy}
          error={deleteModalError}
          onCancel={() => {
            setDeleteDashboardTarget(null);
            setDeleteModalError("");
          }}
          onConfirm={() => void confirmDeleteDashboard()}
        />
      )}
    </WorkspaceFrame>
  );
}
