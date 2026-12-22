"use client";

import { useEffect, useRef, useState } from "react";
import { AuthBackdrop, AuthBrandHero } from "@/components/AuthBackdrop";
import { ThemeToggle } from "@/components/ThemeToggle";
import { workspaceRequest } from "@/lib/workspace";

export function AccountAction({ mode }: { mode: "verify" | "reset" }) {
  const [token, setToken] = useState("");
  const [ready, setReady] = useState(false);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const [error, setError] = useState("");
  const readLink = useRef(false);

  useEffect(() => {
    if (readLink.current) return;
    readLink.current = true;
    const params = new URLSearchParams(window.location.hash.slice(1));
    setToken(params.get("token") || "");
    window.history.replaceState(null, "", window.location.pathname);
    setReady(true);
  }, []);

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!token) return;
    setBusy(true);
    setError("");
    const form = new FormData(event.currentTarget);
    try {
      await workspaceRequest(mode === "verify" ? "/account/verify" : "/account/reset-password", "POST",
        mode === "verify" ? { token } : { token, password: form.get("password") });
      setToken("");
      setDone(true);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Không thể hoàn thành yêu cầu.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="auth-screen" aria-label={mode === "verify" ? "Xác minh email" : "Đặt lại mật khẩu"}>
      <AuthBackdrop />
      <div className="auth-floating-bar">
        <ThemeToggle pill />
      </div>
      <div className="auth-center-stack">
        <AuthBrandHero />
        <form className="auth-card auth-card-form" onSubmit={submit}>
          <h2 className="auth-card-title">{mode === "verify" ? "Xác minh email" : "Đặt lại mật khẩu"}</h2>
          <p className="hint flush">Hoàn thành thao tác để tiếp tục dùng workspace.</p>
          {done ? (
            <p className="auth-notice" role="status">
              {mode === "verify" ? "Email đã được xác minh." : "Mật khẩu đã được đổi. Hãy đăng nhập lại."}
            </p>
          ) : !ready ? (
            <p className="auth-notice" role="status">Đang kiểm tra liên kết…</p>
          ) : !token ? (
            <p className="error" role="alert">Liên kết không hợp lệ. Hãy yêu cầu liên kết mới.</p>
          ) : (
            <>
              {mode === "reset" && (
                <div className="auth-field">
                  <label htmlFor="reset-password">Mật khẩu mới</label>
                  <input id="reset-password" name="password" type="password" minLength={10} maxLength={200} autoComplete="new-password" required />
                </div>
              )}
              {error && <p className="error" role="alert">{error} Hãy yêu cầu liên kết mới nếu liên kết đã hết hạn.</p>}
              <button className="cta-btn auth-submit-btn" disabled={busy}>
                <span>{busy ? "Đang xử lý…" : mode === "verify" ? "Xác minh email" : "Đổi mật khẩu"}</span>
              </button>
            </>
          )}
          <div className="auth-card-footer">
            <a href="/" className="text-link">← Trở về đăng nhập</a>
          </div>
        </form>
      </div>
    </section>
  );
}
