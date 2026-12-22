# Runtime flow by file

This guide traces the current local workspace implementation. Solid arrows represent calls or HTTP requests; dotted arrows represent optional configuration-dependent calls. The component-level view is in [architecture](architecture_diagram.md).

## Entry points

```mermaid
flowchart LR
    Browser[Browser] --> Page[frontend/app/page.tsx]
    Page --> Components[frontend/components/WorkspaceDashboard.tsx and SourceManager.tsx]
    Components --> Client[frontend/lib/workspace.ts]
    Page --> Client
    Client -->|HTTP /backend/api/v1/workspace| Rewrite[frontend/next.config.ts]
    Rewrite -->|HTTP rewrite| Main[src/main.py]
    Main --> Router[src/api/workspace.py]
```

`workspaceRequest` sends same-origin requests including cookies. The Next.js rewrite forwards `/backend/*` to `BACKEND_URL`. FastAPI mounts the workspace router under `/api/v1`; `identity` and `membership` in `workspace.py` check the session and project role.

## Source and semantic model

```mermaid
flowchart TD
    UI[frontend/components/SourceManager.tsx] -->|POST sources or sources/sample| Client[frontend/lib/workspace.ts]
    Client --> API[src/api/workspace.py: connect_source or connect_sample]
    API --> Metadata[src/services/postgres_metadata.py: inspect_schema]
    Metadata --> PG[(PostgreSQL schema)]
    API --> DB[(SQLite source metadata and semantic draft)]
    UI -->|PUT semantic or POST semantic/messages| Edit[src/api/workspace.py: update_semantic or edit_semantic]
    Edit --> Model[src/services/semantic_model.py: validate_model]
    Edit -->|text edits| Agent[src/agents/semantic_edit.py: edit_semantic_model]
    Edit --> DB
    UI -->|POST semantic/confirm| Confirm[src/api/workspace.py: confirm_semantic]
    Confirm --> Model
    Confirm --> DB
    UI -->|POST semantic/preview| Preview[src/api/workspace.py: preview_semantic_metric]
    Preview --> Query[src/services/semantic_query.py: preview_metric]
    Query --> PG
```

Connection secrets for custom sources are encrypted/decrypted by `src/services/source_credentials.py`; metadata, draft revisions and confirmed semantic versions are stored in SQLite. The server validates edits and checks revision before confirmation. The semantic text editor here is a separate deterministic path from the dashboard model planner.

## Dashboard request and refinement

```mermaid
sequenceDiagram
    participant UI as page.tsx / WorkspaceDashboard.tsx
    participant Client as frontend/lib/workspace.ts
    participant API as src/api/workspace.py message
    participant DB as SQLite
    participant Planner as src/agents/semantic_dashboard.py
    participant LLM as src/services/llm.py
    participant Query as src/services/semantic_query.py
    participant PG as PostgreSQL
    UI->>Client: POST dashboard messages (text, expected_version)
    Client->>API: JSON via Next.js rewrite
    API->>DB: membership, prior draft, pending clarification, semantic version
    API->>Planner: plan_semantic_turn(text, model, previous, pending)
    opt provider key configured and no explicit metric selection
        Planner->>LLM: get_llm(classify), structured interpretation
        LLM-->>Planner: command, never SQL
    end
    Planner-->>API: ready, clarification, or error
    alt clarification
        API->>DB: store pending state and messages
        API-->>UI: clarification and options
    else ready
        API->>Query: execute_source_dashboard calls preview_metric
        Query->>PG: read-only parameterized aggregate, EXPLAIN and cost check
        PG-->>Query: aggregate and optional grouped rows
        Query-->>API: preview data
        API->>DB: recheck membership and version, save draft and messages
        API-->>UI: preview JSON
    else error
        API-->>UI: error without preview
    end
```

`semantic_dashboard.py` invokes a one-node LangGraph (`_interpret`). It compares its deterministic plan with the interpretation and validates scope and confirmed KPI dimensions. Without the selected provider key, or when an explicit metric is selected, it uses the deterministic result. A provider failure returns an error. For an unverified interpretation, the pending command requires Builder confirmation; the exact response `Xác nhận cách hiểu` reuses it without another model call. Other clarification choices follow their own pending-state handling and must not be assumed to skip a model call.

`preview_metric` constructs SQL through `aggregate_query`, inspects the source schema, uses a read-only transaction, statement timeout and `EXPLAIN` cost limit. The response is rendered by `frontend/components/WorkspaceDashboard.tsx` and `Dashboard.tsx`. Concurrent draft or schema changes cause a conflict instead of silently overwriting the version.

## Approval and viewing

```mermaid
flowchart LR
    UI[WorkspaceDashboard.tsx] -->|POST approve with version| A[src/api/workspace.py: approve_dashboard]
    A -->|check permission, scope and revision| DB[(SQLite published version)]
    UI -->|GET dashboard| V[src/api/workspace.py: dashboard]
    V -->|Viewer reads published; editor reads draft| DB
    V -->|scope or filters require recomputation| Q[src/services/semantic_query.py: preview_metric]
    Q --> PG[(PostgreSQL)]
    V -->|output JSON| UI
```

Approval checks permission, current draft version and semantic version before saving. Viewer requests are checked against membership, region and fixed scope. The API may re-execute the aggregate for a narrowed view; it does not expose draft history to Viewer.

## Legacy and Review Lab paths

An older workspace dashboard with a `legacy_sample` source follows `src/agents/dashboard_graph.py: plan_turn` and `src/services/dashboard_postgres.py: execute_plan` from `workspace.py` instead of the semantic-source path above. The separate `/builder`, `/viewer` and `/lab` pages use `frontend/lib/api.ts` and `src/api/dashboard_lab.py`; their fixture-driven Review Lab uses `src/services/dashboard_lab.py` and is not the current workspace planner. The standalone `demo/index.html` does not call this workspace. The API also mounts the separate MVP router `src/api/dashboard_mvp.py`.

## File index

| File | Role |
|---|---|
| `frontend/app/page.tsx` | Workspace entry, projects and initial dashboard request |
| `frontend/components/SourceManager.tsx` | Source, schema and semantic review UI |
| `frontend/components/WorkspaceDashboard.tsx` | Conversation, preview and approval UI |
| `frontend/lib/workspace.ts`, `frontend/next.config.ts` | HTTP client and backend rewrite |
| `src/main.py`, `src/api/workspace.py` | Router registration, workspace routes, permissions and SQLite persistence |
| `src/agents/semantic_dashboard.py`, `src/services/llm.py` | Intent planning and optional model client |
| `src/services/semantic_model.py`, `src/services/semantic_query.py` | Confirmed semantic definitions and bounded SQL execution |
| `src/services/postgres_metadata.py`, `src/services/source_credentials.py` | Source inspection and connection credential protection |
