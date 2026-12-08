# KRYPTA

**BUSINESS OPERATIONS PLATFORM** — Build smarter. Operate better.

KRYPTA is an integrated business operations and revenue automation platform. It brings customer relationships, sales execution, communication workflows, and business intelligence into one workspace.

> Status: Active development. Lead management is the first persisted workflow. Authentication, workspace isolation, and external integrations are not yet implemented.

## Current functionality
- React + Vite dashboard using JavaScript.
- FastAPI API with health endpoint.
- Lead CRUD API backed by SQLAlchemy.
- Leads workspace with create, search, status filtering, status updates and deletion.
- Alembic migration for the leads table.
- Pytest coverage for API health and lead lifecycle behavior.

The dashboard overview still contains explicitly labelled illustrative metrics. The Leads workspace reads and writes records in the configured database.

## Planned integrations
- HubSpot: contacts, companies, deals and CRM activity.
- Gmail: customer communication and follow-up workflows.
- Zapier webhooks: event-driven connections to external tools.
- Google Sheets: reporting exports and spreadsheet analysis.

## Technology
| Layer | Technology |
| --- | --- |
| Frontend | JavaScript, React, Vite |
| Backend | Python, FastAPI |
| ORM & migrations | SQLAlchemy 2, Alembic |
| Database | PostgreSQL (SQLite for local quick-start and tests) |
| Tests | Pytest |
| CI/CD | GitHub Actions |
| Deployment target | Render |

**This repository intentionally uses JavaScript, not TypeScript.**

## Getting started
Requirements: Node.js 20+ and Python 3.11+. PostgreSQL is recommended; SQLite is supported for a local quick-start.

1. Copy `.env.example` to `.env`. For SQLite, set `DATABASE_URL=sqlite:///./krypta.db`. For PostgreSQL, use the connection string in `.env.example` and create the database first.
2. Start the API and apply migrations:

```bash
cd apps/api
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

API health: http://localhost:8000/api/v1/health
Interactive docs: http://localhost:8000/docs

3. In another terminal, start the web client:

```bash
cd apps/web
npm install
npm run dev
```

The Vite app runs at http://localhost:5173 and proxies `/api` to the local API.

4. Run backend tests from `apps/api` with `pytest`.

## API overview
| Method | Endpoint | Purpose |
| --- | --- | --- |
| GET | `/api/v1/leads` | List leads; supports search, status, limit and offset |
| POST | `/api/v1/leads` | Create a lead |
| GET | `/api/v1/leads/{id}` | Retrieve a lead |
| PATCH | `/api/v1/leads/{id}` | Update lead fields |
| DELETE | `/api/v1/leads/{id}` | Delete a lead |

Lead statuses: `new`, `contacted`, `qualified`, `disqualified`.

**Security note:** this is an early development API. Authentication and workspace-level authorization are not implemented yet. Do not expose it to untrusted users or use it for sensitive production data until those controls ship.

## Engineering principles
1. Real workflows over decorative dashboards.
2. Modular monolith first; split services only when justified.
3. Provider secrets stay on the server and out of logs.
4. Demo data is labelled and never confused with live data.
5. Ship vertical slices with tests, documentation and useful error states.
6. KRYPTA is independent. No other repository is being replaced or deleted.

## Documentation
- [Architecture](docs/ARCHITECTURE.md)
- [Roadmap](docs/ROADMAP.md)
- [Changelog](CHANGELOG.md)

## License
MIT. See [LICENSE](LICENSE).