"use client";

export function AuthBackdrop() {
  return (
    <>
      <div className="auth-art-backdrop" aria-hidden="true">
        <div className="auth-art-canvas">
          <div className="art-tile" style={{ gridColumn: "span 3" }}>
            <span className="art-tile-label">Đơn giá / m² TB</span>
            <span className="art-tile-val blue">68,4 Tr</span>
            <svg viewBox="0 0 180 38" width="100%" height="38">
              <path
                d="M4,30 C32,26 48,18 76,22 C104,26 128,8 176,6"
                fill="none"
                stroke="var(--accent-bright)"
                strokeWidth="3"
                strokeLinecap="round"
              />
              <circle cx="176" cy="6" r="4" fill="var(--accent-bright)" />
            </svg>
          </div>

          <div className="art-tile" style={{ gridColumn: "span 3" }}>
            <span className="art-tile-label">Tổng tin rao</span>
            <span className="art-tile-val">250.000</span>
            <svg viewBox="0 0 180 38" width="100%" height="38">
              <rect x="8" y="18" width="18" height="18" rx="4" fill="var(--accent)" opacity="0.55" />
              <rect x="36" y="12" width="18" height="24" rx="4" fill="var(--accent)" opacity="0.72" />
              <rect x="64" y="16" width="18" height="20" rx="4" fill="var(--accent)" opacity="0.65" />
              <rect x="92" y="8" width="18" height="28" rx="4" fill="var(--accent-bright)" />
              <rect x="120" y="4" width="18" height="32" rx="4" fill="var(--accent-bright)" />
              <rect x="148" y="10" width="18" height="26" rx="4" fill="var(--accent)" opacity="0.8" />
            </svg>
          </div>

          <div className="art-tile" style={{ gridColumn: "span 3" }}>
            <span className="art-tile-label">Đỉnh biến động</span>
            <span className="art-tile-val blue">+14,2%</span>
            <svg viewBox="0 0 180 38" width="100%" height="38">
              <path
                d="M4,32 L40,26 L78,28 L116,12 L152,15 L176,5"
                fill="none"
                stroke="var(--accent-bright)"
                strokeWidth="3"
                strokeLinecap="round"
              />
            </svg>
          </div>

          <div className="art-tile" style={{ gridColumn: "span 3" }}>
            <span className="art-tile-label">RLS &amp; AST Guard</span>
            <span className="art-tile-val blue">100% OK</span>
            <div className="art-progress-track">
              <div className="art-progress-fill" />
            </div>
          </div>

          <div className="art-tile" style={{ gridColumn: "span 8", gridRow: "span 3" }}>
            <span className="art-tile-label">Xu hướng Đơn giá/m² · Electric Analytics Canvas</span>
            <svg viewBox="0 0 680 240" width="100%" height="100%">
              <defs>
                <linearGradient id="authArtAreaGrad" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor="var(--accent)" stopOpacity="0.45" />
                  <stop offset="100%" stopColor="var(--accent)" stopOpacity="0" />
                </linearGradient>
              </defs>
              <g stroke="var(--chart-grid)" strokeWidth="1">
                <line x1="20" y1="40" x2="660" y2="40" />
                <line x1="20" y1="95" x2="660" y2="95" />
                <line x1="20" y1="150" x2="660" y2="150" />
                <line x1="20" y1="205" x2="660" y2="205" />
              </g>
              <path
                d="M24,180 C110,162 170,120 250,132 C330,144 395,72 478,86 C550,98 605,42 656,36 L656,210 L24,210 Z"
                fill="url(#authArtAreaGrad)"
              />
              <path
                d="M24,180 C110,162 170,120 250,132 C330,144 395,72 478,86 C550,98 605,42 656,36"
                fill="none"
                stroke="var(--accent-bright)"
                strokeWidth="4"
                strokeLinecap="round"
              />
              <path
                d="M24,196 C120,188 190,164 270,152 C350,140 430,118 520,104 C590,94 628,74 656,64"
                fill="none"
                stroke="var(--accent)"
                strokeWidth="3"
                strokeDasharray="7 6"
                strokeLinecap="round"
              />
              <circle cx="478" cy="86" r="7" fill="var(--accent-bright)" />
              <circle cx="656" cy="36" r="8" fill="var(--accent-bright)" />
            </svg>
          </div>

          <div className="art-tile" style={{ gridColumn: "span 4", gridRow: "span 3" }}>
            <span className="art-tile-label">Cơ cấu phân khúc &amp; Z-Score</span>
            <svg viewBox="0 0 260 220" width="100%" height="100%">
              <circle cx="130" cy="110" r="74" fill="none" stroke="var(--surface-tint)" strokeWidth="24" />
              <circle
                cx="130"
                cy="110"
                r="74"
                fill="none"
                stroke="var(--accent)"
                strokeWidth="24"
                strokeDasharray="235 465"
                strokeDashoffset="0"
                transform="rotate(-90 130 110)"
              />
              <circle
                cx="130"
                cy="110"
                r="74"
                fill="none"
                stroke="var(--accent-bright)"
                strokeWidth="24"
                strokeDasharray="140 465"
                strokeDashoffset="-235"
                transform="rotate(-90 130 110)"
              />
              <circle
                cx="130"
                cy="110"
                r="74"
                fill="none"
                stroke="var(--chart-4)"
                strokeWidth="24"
                strokeDasharray="65 465"
                strokeDashoffset="-375"
                transform="rotate(-90 130 110)"
              />
            </svg>
          </div>

          <div className="art-tile" style={{ gridColumn: "span 5" }}>
            <span className="art-tile-label">So sánh Vùng miền</span>
            <div className="art-bars">
              <div className="art-bar" style={{ height: "78%" }} />
              <div className="art-bar bright soft" style={{ height: "52%" }} />
              <div className="art-bar bright" style={{ height: "96%" }} />
              <div className="art-bar" style={{ height: "66%" }} />
              <div className="art-bar bright mid" style={{ height: "84%" }} />
            </div>
          </div>

          <div className="art-tile" style={{ gridColumn: "span 7" }}>
            <span className="art-tile-label">Semantic SQL · Verified Execution</span>
            <div className="art-sql-snippet tabular">
              SELECT d.district_name, AVG(l.price_million / NULLIF(l.area_sqm,0)) AS avg_ppsqm
              <br />
              FROM real_estate_v2.listings l JOIN real_estate_v2.districts d USING (district_id)
              <br />
              GROUP BY 1 ORDER BY 2 DESC LIMIT 50;
            </div>
          </div>
        </div>
      </div>
      <div className="auth-art-scrim" aria-hidden="true" />
    </>
  );
}

export function AuthBrandHero() {
  return (
    <div className="auth-brand-hero">
      <div className="auth-brand-icon" aria-hidden="true">
        <svg
          width="26"
          height="26"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2.3"
          strokeLinecap="round"
          strokeLinejoin="round"
        >
          <path d="M3 3v18h18" />
          <path d="M7 14l4-4 4 3 5-6" />
        </svg>
      </div>
      <h1 className="auth-brand-title">
        NL2<span className="brand-spark">Dashboard</span>
      </h1>
      <p className="auth-brand-sub">Enterprise AI Analytics · Semantic SQL &amp; RLS Verified</p>
    </div>
  );
}
