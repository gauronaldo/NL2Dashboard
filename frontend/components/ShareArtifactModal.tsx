"use client";

import { useEffect, useState } from "react";
import { AnimatedIcon } from "@/components/AnimatedIcon";
import { ContentModal } from "@/components/ContentModal";
import type { ShareRecord } from "@/lib/types";
import { workspaceRequest } from "@/lib/workspace";

type Props = {
  projectId: string;
  dashboardId: string;
  dashboardTitle: string;
  publishedVersion: number;
  defaultRegion: string | null;
  memberRegion: string | null;
  regions?: string[];
  onClose: () => void;
};

export function ShareArtifactModal({
  projectId,
  dashboardId,
  dashboardTitle,
  publishedVersion,
  defaultRegion,
  memberRegion,
  regions = [],
  onClose,
}: Props) {
  const base = `/projects/${projectId}/dashboards/${dashboardId}/shares`;
  const [shares, setShares] = useState<ShareRecord[]>([]);
  const [targetEmail, setTargetEmail] = useState("");
  const [scopeRegion, setScopeRegion] = useState(memberRegion || defaultRegion || "");
  const [expiresHours, setExpiresHours] = useState("168");
  const [createdUrl, setCreatedUrl] = useState("");
  const [copied, setCopied] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    workspaceRequest<ShareRecord[]>(base).then(items => {
      if (active) setShares(items);
    }).catch(e => { if (active) setError((e as Error).message); });
    return () => { active = false; };
  }, [base]);

  useEffect(() => {
    setScopeRegion(memberRegion || defaultRegion || "");
  }, [memberRegion, defaultRegion]);

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") onClose();
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [onClose]);

  async function refresh() {
    setShares(await workspaceRequest<ShareRecord[]>(base));
  }

  async function handleShareUser(event: React.FormEvent) {
    event.preventDefault();
    if (!targetEmail.trim()) return;
    setBusy(true);
    setError("");
    try {
      await workspaceRequest<{ id: string }>(base, "POST", {
        share_type: "user",
        target_email: targetEmail.trim(),
        scope_region: scopeRegion || null,
        expires_in_hours: expiresHours ? Number(expiresHours) : null,
      });
      setTargetEmail("");
      await refresh();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function handleCreatePublicLink() {
    setBusy(true);
    setError("");
    setCreatedUrl("");
    setCopied(false);
    try {
      const res = await workspaceRequest<{ id: string; share_url: string | null }>(base, "POST", {
        share_type: "link",
        scope_region: scopeRegion || null,
        expires_in_hours: expiresHours ? Number(expiresHours) : null,
      });
      if (res.share_url) {
        const fullUrl = `${window.location.origin}${res.share_url}`;
        setCreatedUrl(fullUrl);
        try {
          await navigator.clipboard?.writeText(fullUrl);
          setCopied(true);
        } catch {
          // Clipboard permission may be unavailable in headless contexts.
        }
      }
      await refresh();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function handleRevoke(shareId: string) {
    setBusy(true);
    setError("");
    try {
      await workspaceRequest(`${base}/${shareId}`, "DELETE");
      await refresh();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const fixedRegion = memberRegion || defaultRegion;
  const activeShares = shares.filter(s => !s.revoked_at);
  const revokedShares = shares.filter(s => !!s.revoked_at);

  return (
    <ContentModal onClose={onClose}>
      <div className="modal share-modal" role="dialog" aria-modal="true" aria-labelledby="share-modal-title">
        <div className="row between">
          <div>
            <h2 id="share-modal-title" className="modal-title">Chia sẻ “{dashboardTitle}”</h2>
            <span className="hint">Bản phát hành v{publishedVersion}</span>
          </div>
          <button type="button" className="secondary compact-btn" onClick={onClose}>Đóng</button>
        </div>

        <p className="hint flush">
          Người nhận chỉ xem được số liệu đã phát hành trong phạm vi vùng được cấp. Lịch sử chat và bản nháp không được chia sẻ.
        </p>

        {error && (
          <p className="error flush row" role="alert">
            <AnimatedIcon name="alert" size={16} autoplay />
            <span>{error}</span>
          </p>
        )}

        <div className="share-section">
          <div className="row">
            <label>Phạm vi dữ liệu
              <select value={scopeRegion} disabled={busy || !!fixedRegion} onChange={e => setScopeRegion(e.target.value)}>
                {!fixedRegion && <option value="">Toàn quốc (Toàn bộ dữ liệu)</option>}
                {(regions.length ? regions : fixedRegion ? [fixedRegion] : []).filter(r => !fixedRegion || r === fixedRegion).map(r => (
                  <option key={r} value={r}>{r}</option>
                ))}
              </select>
            </label>
            <label>Thời hạn chia sẻ
              <select value={expiresHours} disabled={busy} onChange={e => setExpiresHours(e.target.value)}>
                <option value="24">24 giờ</option>
                <option value="168">7 ngày</option>
                <option value="720">30 ngày</option>
                <option value="">Không giới hạn</option>
              </select>
            </label>
          </div>
        </div>

        {/* Khối 1: Chia sẻ trực tiếp cho người dùng có tài khoản (kiểu Google Drive Add people) */}
        <section className="share-section">
          <h3>Chia sẻ với người dùng</h3>
          <form className="share-form" onSubmit={e => void handleShareUser(e)}>
            <div className="row">
              <label className="grow-2">
                <span className="sr-only">Email người nhận</span>
                <input
                  type="email"
                  required
                  value={targetEmail}
                  disabled={busy}
                  onChange={e => setTargetEmail(e.target.value)}
                  placeholder="Email người nhận"
                />
              </label>
              <button type="submit" className="no-shrink row" disabled={busy || !targetEmail.trim()}>
                {busy && <AnimatedIcon name="loading" size={14} loop autoplay />}
                <span>{busy ? "Đang gửi…" : "Cấp quyền xem"}</span>
              </button>
            </div>
          </form>
        </section>

        {/* Khối 2: Quyền truy cập chung — Liên kết công khai cho bất kỳ ai xem */}
        <section className="share-section">
          <div className="row between">
            <div>
              <h3>Liên kết xem</h3>
              <p className="hint flush">
                Ai có liên kết đều xem được, không cần đăng nhập.
              </p>
            </div>
            <span className="version-badge">Chỉ xem</span>
          </div>

          <div className="row">
            <button type="button" className="row" disabled={busy} onClick={() => void handleCreatePublicLink()}>
              {busy && <AnimatedIcon name="loading" size={14} loop autoplay />}
              <span>{busy ? "Đang tạo liên kết…" : "Tạo và sao chép liên kết"}</span>
            </button>
          </div>

          {createdUrl && (
            <div className="share-result">
              <strong className="share-result-title">Liên kết đã sẵn sàng</strong>
              <div className="shared-url-row">
                <input readOnly aria-label="Liên kết chia sẻ" value={createdUrl} onClick={e => e.currentTarget.select()} />
                <button
                  type="button"
                  className="secondary compact-btn row"
                  onClick={() => {
                    void navigator.clipboard?.writeText(createdUrl);
                    setCopied(true);
                  }}
                >
                  <AnimatedIcon name={copied ? "checkmark" : "copy"} size={15} autoplay={copied} />
                  <span>{copied ? "Đã sao chép" : "Sao chép"}</span>
                </button>
                <a className="button secondary compact-btn" href={createdUrl} target="_blank" rel="noopener noreferrer">
                  Mở liên kết
                </a>
              </div>
            </div>
          )}
        </section>

        {/* Khối 3: Danh sách người & liên kết đang có quyền truy cập */}
        <div className="share-list">
          <h3 className="share-list-title">Đang có quyền xem ({activeShares.length})</h3>
          {!activeShares.length && <p className="hint flush">Chưa cấp quyền xem cho ai.</p>}
          {activeShares.map(s => (
            <div key={s.id} className="share-item">
              <div>
                <strong>{s.share_type === "link" ? "Bất kỳ ai có liên kết" : s.target_email}</strong>
                <small>
                  v{s.artifact_version} · Phạm vi: {s.scope_region || "Toàn quốc"} · Tạo bởi {s.created_by}
                  {s.expires_at ? ` · Hết hạn ${new Date(s.expires_at * 1000).toLocaleDateString("vi-VN")}` : " · Không giới hạn"}
                </small>
              </div>
              <button type="button" className="secondary compact-btn" disabled={busy} onClick={() => void handleRevoke(s.id)}>
                Thu hồi
              </button>
            </div>
          ))}
          {revokedShares.length > 0 && (
            <details className="revoked-shares">
              <summary className="hint">Đã thu hồi ({revokedShares.length})</summary>
              <div className="share-list">
                {revokedShares.map(s => (
                  <div key={s.id} className="share-item revoked">
                    <div>
                      <strong>{s.share_type === "link" ? "Liên kết đã thu hồi" : s.target_email}</strong>
                      <small>v{s.artifact_version} · {s.scope_region || "Toàn quốc"} · Tạo bởi {s.created_by}</small>
                    </div>
                  </div>
                ))}
              </div>
            </details>
          )}
        </div>
      </div>
    </ContentModal>
  );
}
