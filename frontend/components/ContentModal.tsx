"use client";

import { useEffect } from "react";
import { createPortal } from "react-dom";

type Props = {
  onClose: () => void;
  children: React.ReactNode;
};

export function ContentModal({ onClose, children }: Props) {
  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") onClose();
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [onClose]);

  const portalRoot = typeof document !== "undefined" ? document.getElementById("workspace-modal-root") : null;
  const scoped = !!portalRoot;

  const content = (
    <div
      className={`modal-backdrop ${scoped ? "scoped" : ""}`}
      role="presentation"
      onClick={event => {
        if (event.target === event.currentTarget || (event.target as HTMLElement).classList.contains("modal-stage")) {
          onClose();
        }
      }}
    >
      {scoped ? <div className="modal-stage">{children}</div> : children}
    </div>
  );

  return portalRoot ? createPortal(content, portalRoot) : content;
}
