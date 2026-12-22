# Project context — NL2Dashboard

Team 149 builds a natural-language dashboard prototype for real estate analytics. The workspace UI uses Next.js, the API uses FastAPI, and the seeded warehouse uses PostgreSQL. Workspace metadata is persisted locally in SQLite.

- Start with `docker compose up --build`, then open http://localhost:3000.
- Run backend tests with `python -m pytest`; see `eval/README.md` for evaluation.
- The real-estate fixtures and semantic definitions are the basis for demo results.
- Dashboard changes require validation and approval before viewer publication. Access and cost controls belong in deterministic application code.
- Configure secrets locally using `.env.example` and install AI logging hooks with the setup scripts.
- Consult `docs/workspace.md` for prototype limits and `docs/architecture_diagram.md` for the current flow.

- Current G2 evidence: [23 November verification](docs/g2_readiness.md). OpenAI is the default provider; local Beeknoee/Gemini is an environment-selected replacement. Auth/workspace expansion remains paused.
