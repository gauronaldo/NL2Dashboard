"use client";

import { useEffect, useState } from "react";

type Theme = "light" | "dark";

const STORAGE_KEY = "nl2dashboard_theme";

function readInitialTheme(): Theme {
  if (typeof document !== "undefined") {
    const attr = document.documentElement.dataset.theme;
    if (attr === "dark" || attr === "light") return attr;
  }
  return "dark";
}

export function ThemeToggle({
  compact = false,
  iconOnly = false,
  pill = false,
}: {
  compact?: boolean;
  iconOnly?: boolean;
  pill?: boolean;
}) {
  const [theme, setTheme] = useState<Theme>("dark");

  useEffect(() => {
    setTheme(readInitialTheme());
  }, []);

  function toggle() {
    const next: Theme = theme === "dark" ? "light" : "dark";
    setTheme(next);
    document.documentElement.dataset.theme = next;
    try {
      window.localStorage.setItem(STORAGE_KEY, next);
    } catch {
      // Ignore storage errors in restricted contexts.
    }
  }

  const className = pill
    ? "auth-theme-pill"
    : iconOnly
      ? "topbar-icon-btn"
      : `secondary theme-toggle ${compact ? "compact-btn" : ""}`;

  const label = pill
    ? theme === "dark"
      ? "Dark · Electric Blue"
      : "Light · Dark Blue"
    : theme === "dark"
      ? "Sáng"
      : "Tối";

  return (
    <button
      type="button"
      className={className}
      aria-label={theme === "dark" ? "Chuyển sang chế độ Light · Dark Blue" : "Chuyển sang chế độ Dark · Electric Blue"}
      aria-pressed={theme === "dark"}
      title={theme === "dark" ? "Chế độ Light · Dark Blue" : "Chế độ Dark · Electric Blue"}
      onClick={toggle}
    >
      {theme === "dark" ? (
        <svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <circle cx="12" cy="12" r="4" />
          <path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41" />
        </svg>
      ) : (
        <svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z" />
        </svg>
      )}
      {!iconOnly && <span>{label}</span>}
    </button>
  );
}
