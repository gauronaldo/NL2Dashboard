"use client";

import { useMemo, useRef, useState } from "react";
import { AnimatedIcon } from "@/components/AnimatedIcon";

export type WorkspaceMember = {
  id?: string;
  email: string;
  name: string;
  role: string;
  approve: number;
  region: string | null;
};

type RoleFilter = "all" | "admin" | "editor" | "viewer";

type Props = {
  projectName: string;
  members: WorkspaceMember[];
  availableRegions: string[];
  isOwner: boolean;
  busy: boolean;
  onSaveMember: (payload: {
    email: string;
    role: string;
    approve: boolean;
    region: string | null;
  }) => Promise<boolean>;
  onDeleteMember: (email: string) => Promise<boolean>;
  onTransferOwnership: (payload: {
    target_email: string;
    confirm_project_name: string;
    previous_owner_role: string;
  }) => Promise<boolean>;
};

const ROLE_LABELS: Record<string, string> = {
  owner: "Chủ project",
  admin: "Project Admin",
  editor: "Editor",
  viewer: "Viewer",
};

const ROLE_DESCRIPTIONS: Record<string, string> = {
  admin: "Quản lý thành viên, chỉnh nguồn dữ liệu và duyệt phát hành dashboard.",
  editor: "Tạo, chỉnh sửa bản nháp dashboard; cần cấp thêm quyền nếu được phát hành.",
  viewer: "Chỉ xem các dashboard đã phát hành trong phạm vi vùng dữ liệu được cấp.",
};

const EMPTY_FORM = { email: "", role: "editor", approve: false, region: "" };

export function MembersPanel({
  projectName,
  members,
  availableRegions,
  isOwner,
  busy,
  onSaveMember,
  onDeleteMember,
  onTransferOwnership,
}: Props) {
  const [search, setSearch] = useState("");
  const [roleFilter, setRoleFilter] = useState<RoleFilter>("all");
  const [editingEmail, setEditingEmail] = useState<string | null>(null);
  const [form, setForm] = useState(EMPTY_FORM);
  const [notice, setNotice] = useState("");
  const [transfer, setTransfer] = useState({
    target_email: "",
    confirm_project_name: "",
    previous_owner_role: "admin",
  });

  const emailInputRef = useRef<HTMLInputElement>(null);
  const roleSelectRef = useRef<HTMLSelectElement>(null);

  const stats = useMemo(() => {
    const builders = members.filter(m => m.role === "owner" || m.role === "admin" || m.role === "editor").length;
    const viewers = members.filter(m => m.role === "viewer").length;
    const approvers = members.filter(m => m.role === "owner" || m.role === "admin" || !!m.approve).length;
    return { total: members.length, builders, viewers, approvers };
  }, [members]);

  const filteredMembers = useMemo(() => {
    const q = search.trim().toLowerCase();
    return members.filter(m => {
      if (roleFilter !== "all" && m.role !== roleFilter) return false;
      if (!q) return true;
      return m.name.toLowerCase().includes(q) || m.email.toLowerCase().includes(q);
    });
  }, [members, roleFilter, search]);

  const nonOwnerMembers = useMemo(() => members.filter(m => m.role !== "owner"), [members]);
  const transferReady =
    !busy &&
    transfer.target_email.trim().length > 0 &&
    transfer.confirm_project_name.trim() === projectName;

  function startEdit(m: WorkspaceMember) {
    setForm({ email: m.email, role: m.role, approve: !!m.approve, region: m.region || "" });
    setEditingEmail(m.email);
    setNotice("");
    requestAnimationFrame(() => roleSelectRef.current?.focus());
  }

  function cancelEdit() {
    setForm(EMPTY_FORM);
    setEditingEmail(null);
    setNotice("");
    requestAnimationFrame(() => emailInputRef.current?.focus());
  }

  return (
    <div className="members-layout">
      <div className="members-main">
        <div className="panel members-list-panel">
          <div className="members-panel-head">
            <div>
              <h2>Thành viên</h2>
              <p className="hint flush">Chủ project giữ toàn quyền cho đến khi nhượng quyền cho người khác.</p>
            </div>
          </div>

          <div className="members-summary" aria-label="Tổng quan thành viên">
            <div className="members-stat">
              <strong>{stats.total}</strong>
              <span>Tổng thành viên</span>
            </div>
            <div className="members-stat">
              <strong>{stats.builders}</strong>
              <span>Quản trị &amp; Editor</span>
            </div>
            <div className="members-stat">
              <strong>{stats.viewers}</strong>
              <span>Viewer</span>
            </div>
            <div className="members-stat">
              <strong>{stats.approvers}</strong>
              <span>Có quyền duyệt</span>
            </div>
          </div>

          <div className="members-toolbar">
            <input
              type="search"
              aria-label="Tìm thành viên theo tên hoặc email"
              placeholder="Tìm theo tên hoặc email…"
              value={search}
              onChange={e => setSearch(e.target.value)}
            />
            <div className="members-filter-chips" role="group" aria-label="Lọc theo vai trò">
              {(
                [
                  ["all", "Tất cả"],
                  ["admin", "Admin"],
                  ["editor", "Editor"],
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

          {filteredMembers.length > 0 ? (
            <div className="members-list">
              {filteredMembers.map(m => {
                const roleKey = ["owner", "admin", "editor", "viewer"].includes(m.role) ? m.role : "viewer";
                const canApprove = m.role === "owner" || m.role === "admin" || !!m.approve;
                const isEditing = editingEmail === m.email;
                return (
                  <div className={`member-row ${isEditing ? "editing" : ""}`} key={m.email}>
                    <div className="member-identity">
                      <span className={`member-avatar role-${roleKey}`} aria-hidden="true">
                        {(m.name || m.email).slice(0, 1).toUpperCase()}
                      </span>
                      <div className="member-info">
                        <div className="member-title-line">
                          <strong>{m.name}</strong>
                          <span className="member-email">{m.email}</span>
                        </div>
                        <div className="member-badges">
                          <span className={`member-badge role-${roleKey}`}>
                            {ROLE_LABELS[m.role] || m.role}
                          </span>
                          <span className="member-badge">
                            Phạm vi: {m.region || "Toàn bộ"}
                          </span>
                          {canApprove && (
                            <span className="member-badge member-badge-approve">
                              <AnimatedIcon name="checkmark" size={12} autoplay />
                              <span>Có quyền duyệt</span>
                            </span>
                          )}
                        </div>
                      </div>
                    </div>
                    {m.role !== "owner" && (
                      <div className="row member-actions">
                        <button
                          type="button"
                          className="secondary compact-btn"
                          onClick={() => startEdit(m)}
                        >
                          {isEditing ? "Đang chỉnh" : "Chỉnh quyền"}
                        </button>
                        <button
                          type="button"
                          className="secondary compact-btn danger-btn row"
                          disabled={busy}
                          onClick={() => {
                            if (!window.confirm(`Xóa thành viên ${m.email} khỏi project?`)) return;
                            void onDeleteMember(m.email).then(ok => {
                              if (!ok) return;
                              if (editingEmail === m.email) {
                                setForm(EMPTY_FORM);
                                setEditingEmail(null);
                              }
                              setNotice(`Đã xóa ${m.email} khỏi project.`);
                            });
                          }}
                        >
                          <AnimatedIcon name="trash" size={14} />
                          <span>Xóa</span>
                        </button>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          ) : (
            <div className="members-empty">
              <p className="hint flush">Không tìm thấy thành viên khớp bộ lọc.</p>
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
            </div>
          )}

          {members.length <= 1 && (
            <p className="hint members-collab-tip">
              Project hiện chỉ có bạn. Hãy dùng biểu mẫu bên phải để mời Editor hoặc Viewer theo từng vùng dữ liệu.
            </p>
          )}
        </div>
      </div>

      <aside className="members-sidebar" aria-label="Thao tác thành viên">
        <form
          className="panel auth-form member-form"
          onSubmit={e => {
            e.preventDefault();
            const savedEmail = form.email.trim();
            const wasEditing = editingEmail !== null;
            void onSaveMember({
              email: savedEmail,
              role: form.role,
              approve: form.approve,
              region: form.region.trim() || null,
            }).then(ok => {
              if (!ok) return;
              setNotice(wasEditing ? `Đã cập nhật quyền cho ${savedEmail}.` : `Đã lưu thành viên ${savedEmail}.`);
              if (wasEditing) {
                setForm(EMPTY_FORM);
                setEditingEmail(null);
              } else {
                setForm(prev => ({ ...prev, email: "" }));
              }
            });
          }}
        >
          <div className="row between member-form-head">
            <h2>{editingEmail ? "Chỉnh quyền thành viên" : "Thêm thành viên"}</h2>
            {editingEmail && (
              <button type="button" className="secondary compact-btn" onClick={cancelEdit}>
                Hủy chỉnh
              </button>
            )}
          </div>
          {editingEmail && (
            <p className="hint flush">
              Đang chỉnh quyền cho <strong>{editingEmail}</strong>
            </p>
          )}
          {notice && (
            <p role="status" className="member-notice row">
              <AnimatedIcon name="checkmark" size={14} autoplay />
              <span>{notice}</span>
            </p>
          )}
          <label>
            Email
            <input
              ref={emailInputRef}
              type="email"
              required
              readOnly={!!editingEmail}
              value={form.email}
              placeholder="ten@congty.vn"
              onChange={e => setForm({ ...form, email: e.target.value })}
            />
          </label>
          <label>
            Vai trò
            <select
              ref={roleSelectRef}
              value={form.role}
              onChange={e => setForm({ ...form, role: e.target.value, approve: false })}
            >
              {isOwner && <option value="admin">Project Admin</option>}
              <option value="editor">Editor</option>
              <option value="viewer">Viewer</option>
            </select>
          </label>
          <p className="hint flush member-role-hint">
            {ROLE_DESCRIPTIONS[form.role] || ROLE_DESCRIPTIONS.viewer}
          </p>
          <label>
            Phạm vi dữ liệu
            {availableRegions.length > 0 ? (
              <select value={form.region} onChange={e => setForm({ ...form, region: e.target.value })}>
                <option value="">Toàn bộ</option>
                {availableRegions.map(r => (
                  <option key={r} value={r}>
                    {r}
                  </option>
                ))}
              </select>
            ) : (
              <input
                value={form.region}
                placeholder="Để trống = Toàn bộ (VD: Miền Bắc, Miền Trung)"
                onChange={e => setForm({ ...form, region: e.target.value })}
              />
            )}
          </label>
          {form.role === "editor" && (
            <label className="check">
              <input
                type="checkbox"
                checked={form.approve}
                onChange={e => setForm({ ...form, approve: e.target.checked })}
              />
              <span>Cho phép duyệt và phát hành dashboard</span>
            </label>
          )}
          <button className="row" disabled={busy}>
            {busy && <AnimatedIcon name="loading" size={14} loop autoplay />}
            <span>{busy ? "Đang lưu…" : editingEmail ? "Cập nhật quyền" : "Lưu quyền"}</span>
          </button>
        </form>

        {isOwner && (
          <details className="panel member-danger-card">
            <summary className="member-danger-summary">
              <span>Nhượng quyền Chủ project</span>
              <span className="member-danger-tag">Nhạy cảm</span>
            </summary>
            <form
              className="auth-form member-form member-danger-form"
              onSubmit={e => {
                e.preventDefault();
                void onTransferOwnership(transfer).then(ok => {
                  if (!ok) return;
                  setTransfer({
                    target_email: "",
                    confirm_project_name: "",
                    previous_owner_role: "admin",
                  });
                });
              }}
            >
              <p className="hint flush">
                Sau khi nhượng quyền, người nhận sẽ trở thành Chủ project mới.
              </p>
              <label>
                Email thành viên nhận quyền
                <input
                  type="email"
                  required
                  list="transfer-member-options"
                  value={transfer.target_email}
                  onChange={e => setTransfer({ ...transfer, target_email: e.target.value })}
                  placeholder="admin@company.vn"
                />
                {nonOwnerMembers.length > 0 && (
                  <datalist id="transfer-member-options">
                    {nonOwnerMembers.map(m => (
                      <option key={m.email} value={m.email}>
                        {m.name} ({ROLE_LABELS[m.role] || m.role})
                      </option>
                    ))}
                  </datalist>
                )}
              </label>
              <label>
                Vai trò của bạn sau khi nhượng
                <select
                  value={transfer.previous_owner_role}
                  onChange={e => setTransfer({ ...transfer, previous_owner_role: e.target.value })}
                >
                  <option value="admin">Project Admin</option>
                  <option value="editor">Editor</option>
                  <option value="viewer">Viewer</option>
                </select>
              </label>
              <label>
                Nhập lại tên project ({projectName}) để xác nhận
                <input
                  required
                  value={transfer.confirm_project_name}
                  onChange={e => setTransfer({ ...transfer, confirm_project_name: e.target.value })}
                  placeholder={projectName}
                />
              </label>
              <button className="danger-submit-btn" disabled={!transferReady}>
                Xác nhận nhượng quyền
              </button>
            </form>
          </details>
        )}
      </aside>
    </div>
  );
}
