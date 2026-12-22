"use client";

import { useState } from "react";
import { ContentModal } from "@/components/ContentModal";

type Props = {
  title: string;
  itemName: string;
  description: string;
  confirmLabel: string;
  requireExactName?: boolean;
  busy: boolean;
  error?: string;
  onCancel: () => void;
  onConfirm: (typedName: string) => void;
};

export function ConfirmDeleteModal({
  title,
  itemName,
  description,
  confirmLabel,
  requireExactName = false,
  busy,
  error = "",
  onCancel,
  onConfirm,
}: Props) {
  const [typedName, setTypedName] = useState("");
  const canConfirm = !busy && (!requireExactName || typedName.trim() === itemName);

  return (
    <ContentModal
      onClose={() => {
        if (!busy) onCancel();
      }}
    >
      <section
        className="modal confirm-delete-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="confirm-delete-title"
      >
        <h2 id="confirm-delete-title" className="modal-title">
          {title}
        </h2>

        <div className="confirm-delete-warning" role="note">
          <p className="flush">
            Bạn sắp xóa vĩnh viễn <strong>“{itemName}”</strong>.
          </p>
          <p className="hint flush">{description}</p>
        </div>

        <form
          onSubmit={event => {
            event.preventDefault();
            if (canConfirm) onConfirm(typedName.trim());
          }}
        >
          {requireExactName && (
            <div className="auth-field" style={{ marginBottom: 14 }}>
              <label htmlFor="confirm-delete-name">
                Nhập chính xác tên <strong>{itemName}</strong> để xác nhận xóa
              </label>
              <input
                id="confirm-delete-name"
                type="text"
                autoFocus
                disabled={busy}
                value={typedName}
                onChange={event => setTypedName(event.target.value)}
                placeholder={itemName}
              />
            </div>
          )}

          {error && (
            <p className="error" role="alert">
              {error}
            </p>
          )}

          <div className="row end">
            <button type="button" className="secondary" disabled={busy} onClick={onCancel}>
              Hủy
            </button>
            <button type="submit" className="btn-danger-solid" disabled={!canConfirm}>
              {busy ? "Đang xóa…" : confirmLabel}
            </button>
          </div>
        </form>
      </section>
    </ContentModal>
  );
}
