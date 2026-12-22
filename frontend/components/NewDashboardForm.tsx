"use client";

import { useEffect, useRef, useState } from "react";
import type { WorkspaceSource } from "@/lib/types";

export type { WorkspaceSource };

type Props = {
  sources: WorkspaceSource[];
  sourceId: string;
  busy: boolean;
  hasHistory: boolean;
  onSource: (id: string) => void;
  onConnect: () => void;
  onDeleteHistory: () => void;
  onCreate: (question: string, metricId?: string, title?: string) => void;
  onCreateMulti?: (title: string, metricIds: string[], question?: string) => void;
  onCancel?: () => void;
};

const STARTER_PROMPTS = [
  "Đơn giá/m² bình quân theo tháng",
  "Đơn giá/m² bình quân theo quận/huyện Top 5 Miền Trung",
  "Số lượng tin rao theo khu vực",
  "Giá rao trung bình theo phân khúc giá",
];

export function NewDashboardForm({
  sources,
  sourceId,
  busy,
  hasHistory,
  onSource,
  onConnect,
  onDeleteHistory,
  onCreate,
  onCreateMulti,
  onCancel,
}: Props) {
  const [question, setQuestion] = useState("");
  const [multiTitle, setMultiTitle] = useState("");
  const [selectedMetricIds, setSelectedMetricIds] = useState<string[]>([]);
  const input = useRef<HTMLTextAreaElement>(null);

  const confirmedSources = sources.filter(item => item.can_create && !!item.confirmed_version);
  useEffect(() => {
    if (confirmedSources.length > 0 && (!sourceId || !confirmedSources.some(item => item.id === sourceId))) {
      onSource(confirmedSources[0].id);
    }
  }, [sourceId, confirmedSources, onSource]);

  const source = sources.find(item => item.id === sourceId);
  const canStart = !!source?.can_create && !!source.confirmed_version;

  const toggleMetricId = (id: string) => {
    setSelectedMetricIds(prev => (prev.includes(id) ? prev.filter(x => x !== id) : [...prev, id]));
  };

  const canSubmit = canStart && (selectedMetricIds.length >= 1 || question.trim().length > 0);

  const submitUnified = () => {
    if (!source || !canSubmit || busy) return;
    if (selectedMetricIds.length >= 1 && onCreateMulti) {
      const chosenLabels = source.metrics
        .filter(m => selectedMetricIds.includes(m.id))
        .map(m => m.label);
      const fallbackTitle =
        selectedMetricIds.length === 1
          ? chosenLabels[0] || "Dashboard"
          : `Tổng quan: ${chosenLabels.slice(0, 3).join(" · ")}`;
      const title = (multiTitle.trim() || question.trim() || fallbackTitle).slice(0, 120);
      onCreateMulti(title, selectedMetricIds, question.trim() || undefined);
      return;
    }
    if (question.trim()) {
      onCreate(question.trim(), undefined, multiTitle.trim() || undefined);
    }
  };

  return (
    <section className="dashboard-compose panel">
      <div className="compose-intro">
        <div>
          <h2>Tạo dashboard</h2>
          <p className="hint flush">
            Đặt câu hỏi hoặc chọn ít nhất một chỉ số bên dưới để khởi tạo dashboard
          </p>
        </div>
        {onCancel && (
          <div className="row">
            <button type="button" className="secondary" disabled={busy} onClick={onCancel}>
              Đóng
            </button>
          </div>
        )}
      </div>

      <form
        className="multi-metric-compose"
        onSubmit={event => {
          event.preventDefault();
          submitUnified();
        }}
      >
        {canStart && (
          <label>
            Tên dashboard (tùy chọn)
            <input
              type="text"
              maxLength={120}
              disabled={busy}
              value={multiTitle}
              onChange={e => setMultiTitle(e.target.value)}
              placeholder="VD: Tổng quan thị trường bất động sản"
            />
          </label>
        )}

        {canStart && source.metrics.length > 0 && (
          <>
            <div className="row between wrap">
              <span className="hint flush">
                Chọn chỉ số (ít nhất 1 chỉ số hoặc nhập câu hỏi bên dưới):
              </span>
              <div className="row">
                {selectedMetricIds.length > 0 && (
                  <button
                    type="button"
                    className="secondary compact-btn"
                    disabled={busy}
                    onClick={() => setSelectedMetricIds([])}
                  >
                    Bỏ chọn
                  </button>
                )}
                <button
                  type="button"
                  className="secondary compact-btn"
                  disabled={busy}
                  onClick={() => setSelectedMetricIds(source.metrics.slice(0, 4).map(m => m.id))}
                >
                  Chọn nhanh {Math.min(4, source.metrics.length)} chỉ số đầu
                </button>
              </div>
            </div>
            <div className="multi-metric-grid" role="group" aria-label="Chọn chỉ số khởi tạo dashboard">
              {source.metrics.map(metric => {
                const checked = selectedMetricIds.includes(metric.id);
                return (
                  <button
                    key={metric.id}
                    type="button"
                    disabled={busy}
                    aria-pressed={checked}
                    className={`multi-metric-option ${checked ? "selected" : ""}`}
                    onClick={() => toggleMetricId(metric.id)}
                  >
                    <span className="multi-check" aria-hidden="true">{checked ? "✓" : "+"}</span>
                    <span>
                      {metric.label}
                      {source.metrics.some(other => other.id !== metric.id && other.label === metric.label)
                        ? ` (${metric.id})`
                        : ""}
                    </span>
                  </button>
                );
              })}
            </div>
          </>
        )}

        <div>
          <label htmlFor="new-dashboard-name" className="sr-only">
            Yêu cầu dashboard bằng ngôn ngữ tự nhiên
          </label>
          <textarea
            id="new-dashboard-name"
            ref={input}
            name="question"
            maxLength={1000}
            value={question}
            disabled={busy}
            placeholder="Hoặc nhập câu hỏi tiếng Việt tự nhiên… VD: Đơn giá/m² bình quân theo quận/huyện Top 5 Miền Trung"
            onChange={event => setQuestion(event.target.value)}
          />
        </div>

        <div className="compose-footer">
          <div className="compose-tools">
            <button type="button" className="secondary" onClick={onConnect}>
              Cấu hình nguồn &amp; chỉ số
            </button>
            {hasHistory && (
              <details className="compose-more">
                <summary>Thao tác khác</summary>
                <button type="button" className="danger-link" disabled={busy} onClick={onDeleteHistory}>
                  Xóa lịch sử của nguồn này
                </button>
              </details>
            )}
            {selectedMetricIds.length > 0 && (
              <span className="hint flush">Đã chọn {selectedMetricIds.length} chỉ số</span>
            )}
          </div>
          <button type="submit" disabled={busy || !canSubmit}>
            {busy
              ? "Đang khởi tạo…"
              : selectedMetricIds.length > 0
                ? `Tạo dashboard (${selectedMetricIds.length} chỉ số)`
                : "Tạo dashboard"}
          </button>
        </div>
      </form>

      {canStart && (
        <div className="prompt-gallery">
          <span>Câu hỏi mẫu</span>
          {STARTER_PROMPTS.map(sample => (
            <button
              type="button"
              key={sample}
              className="prompt-card-btn"
              disabled={busy}
              onClick={() => {
                setQuestion(sample);
                input.current?.focus();
              }}
            >
              {sample}
            </button>
          ))}
        </div>
      )}

      {!canStart && (
        <p className="compose-notice" role="status">
          Project chưa có nguồn dữ liệu đã xác nhận. Kết nối dữ liệu mẫu hoặc PostgreSQL của bạn ở mục Nguồn dữ liệu.
        </p>
      )}
    </section>
  );
}
