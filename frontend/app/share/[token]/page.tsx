"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { Dashboard } from "@/components/Dashboard";
import { ThemeToggle } from "@/components/ThemeToggle";
import { buildSnapshotHtml } from "@/lib/snapshot";
import type { DashboardArtifact } from "@/lib/types";
import { workspaceRequest } from "@/lib/workspace";

type SharedPayload = {
  share_id: string;
  project_name: string;
  scope_region: string | null;
  frozen: boolean;
  shared_by: string;
  shared_at: number;
  expires_at: number | null;
  artifact: DashboardArtifact;
};

export default function SharedArtifactPage() {
  const params = useParams<{ token: string }>();
  const token = params?.token || "";
  const [data, setData] = useState<SharedPayload | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!token) {
      setLoading(false);
      return;
    }
    let active = true;
    workspaceRequest<SharedPayload>(`/shared/${encodeURIComponent(token)}`)
      .then(res => { if (active) setData(res); })
      .catch(e => { if (active) setError((e as Error).message); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [token]);

  if (loading) {
    return (
      <main className="shared-artifact-page">
        <div className="panel" role="status" aria-label="Đang tải Dashboard Artifact">
          <div className="skeleton-shimmer skeleton-block w-36" />
          <div className="skeleton-shimmer skeleton-block skeleton-title" />
          <div className="skeleton-shimmer skeleton-block skeleton-chart" />
        </div>
      </main>
    );
  }

  if (error || !data) {
    return (
      <main className="shared-artifact-page">
        <div className="panel">
          <div className="row between shared-error-head">
            <span className="eyebrow">NL2Dashboard · Chế độ chỉ xem</span>
            <ThemeToggle compact />
          </div>
          <h1>Không thể mở liên kết chia sẻ</h1>
          <p className="error" role="alert">{error || "Liên kết không hợp lệ hoặc đã bị thu hồi."}</p>
        </div>
      </main>
    );
  }

  const { artifact } = data;

  return (
    <main className="shared-artifact-page">
      <header className="panel shared-header">
        <div>
          <div className="row shared-meta">
            <span className="eyebrow">{data.project_name}</span>
            <span className="version-badge">Chỉ xem · v{artifact.version}</span>
          </div>
          <h1>{artifact.title}</h1>
          <p className="hint flush">
            Phạm vi dữ liệu: <strong>{data.scope_region || "Toàn quốc"}</strong> · Duyệt bởi {artifact.published_by} · Chia sẻ bởi {data.shared_by} lúc {new Date(data.shared_at * 1000).toLocaleString("vi-VN")}
          </p>
        </div>
        <div className="row">
          <ThemeToggle compact />
          <button
            type="button"
            className="secondary compact-btn"
            onClick={() => window.print()}
          >
            In / Lưu PDF
          </button>
          <button
            type="button"
            className="secondary compact-btn"
            onClick={() => {
              const url = URL.createObjectURL(new Blob([buildSnapshotHtml(artifact.output, artifact.widgets)], { type: "text/html;charset=utf-8" }));
              const link = document.createElement("a");
              link.href = url;
              link.download = `${artifact.title.toLowerCase().replace(/\s+/g, "-")}.html`;
              link.click();
              setTimeout(() => URL.revokeObjectURL(url), 1000);
            }}
          >
            Tải HTML
          </button>
        </div>
      </header>

      <Dashboard output={artifact.output} widgets={artifact.widgets} />
    </main>
  );
}
