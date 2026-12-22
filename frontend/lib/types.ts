export type Trace = { stage: string; decision: string; detail: Record<string, unknown>; code?: string; elapsed_ms: number };
export type ChartKind =
  | "bar"
  | "horizontal_bar"
  | "line"
  | "area"
  | "composed"
  | "pie"
  | "donut"
  | "scatter"
  | "radar"
  | "treemap"
  | "funnel"
  | "kpi_card"
  | "table";
export type Plan = { metric: string; region: string | null; quarter: string | null; chart: ChartKind; chart_reason?: string; title: string; title_explicit?: boolean; variant: string; dimension_value?: string | null };
export type Series = { label: string; value: number; filter_value?: string | null }[];
export type AnalyticsMeta = {
  delta?: { from_label: string; to_label: string; diff: number; pct: number | null; direction: string } | null;
  anomalies?: { label: string; value: number; kind: string; z_score: number }[];
  top?: { label: string; value: number; share_pct: number | null } | null;
};
export type Result = { total: number; unit: string; time_scope?: string; by_region: Series; by_quarter: Series; insight: string; source: string; series?: Series; dimension_label?: string | null; dimension_filterable?: boolean; dimension_value?: string | null; temporal?: boolean; analytics?: AnalyticsMeta };
export type AgentFallback = {
  reason: string;
  suggestions?: MetricChoice[];
  prompts?: string[];
  scope_options?: string[];
  can_open_source?: boolean;
};
export type Output = { ok: boolean; plan?: Plan; sql?: string; result?: Result; warnings?: string[]; trace: Trace[]; error?: { code: string; message: string; stage: string; fallback?: AgentFallback }; elapsed_ms: number; version?: number; source_kind?: "custom"; supports_quarter?: boolean; metric_definition?: { label: string; unit: string; aggregation?: string; additive?: boolean; formula: string; filters: string[] } };
export type DashboardWidget = { id: string; title: string; col_span: 1 | 2; axis?: "series" | "by_quarter" | "by_region"; output: Output; filter_note?: string };
export type FilterKind = "region" | "quarter" | "dimension";
export type FilterState = { region: string; quarter: string; dimensionValue: string };
export type DashboardArtifact = { dashboard_id: string; title: string; version: number; published_by: string; published_at: number; scope_region: string | null; widgets: DashboardWidget[]; output: Output };
export type ShareRecord = { id: string; artifact_version: number; share_type: "link" | "user"; target_email: string | null; scope_region: string | null; created_by: string; created_at: number; expires_at: number | null; revoked_at: number | null };
export type SharedWithMeItem = { id: string; dashboard_id: string; project_id: string; artifact_version: number; scope_region: string | null; created_by: string; created_at: number; expires_at: number | null; project_name: string | null; dashboard_title: string | null };
export type Session = { id: string; title: string; version: number; messages: { text: string; output: Output }[]; draft: Output | null; approved: Output | null; versions?: { version: number; plan: Plan; total: number; warnings: string[]; approved: boolean }[] };
export type Catalog = { name: string; description: string; tables: Record<string, string[]>; relations: string[]; metrics: Record<string, { label: string; unit: string; definition: string; formula: string; lineage: string[] }>; ambiguities: string[] };
export type Scenario = { id: string; category: string; prompt: string; expected: Record<string, unknown> };
export type Report = { id: string; mode: string; note: string; total: number; passed: number; categories: Record<string, { passed: number; total: number }>; metrics: Record<string, { passed: number; total: number }>; results: { id: string; category: string; passed: boolean; expected: Record<string, unknown>; actual: Record<string, unknown>; trace: Trace[]; elapsed_ms: number }[] };
export type MetricChoice = { id: string; label: string; unit?: string };
export type WorkspaceSource = {
  id: string;
  name: string;
  kind?: string;
  schema_name?: string;
  confirmed_version: number | null;
  can_create: boolean;
  created_at?: number;
  regions?: string[];
  metrics: MetricChoice[];
};
