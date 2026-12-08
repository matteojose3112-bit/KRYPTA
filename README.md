# KRYPTA

<p align="center"><strong>BUSINESS OPERATIONS PLATFORM</strong><br/><em>Build smarter. Operate better.</em></p>

KRYPTA is an integrated business operations and revenue automation platform. It brings customer relationships, sales execution, communication workflows, and business intelligence into one coherent workspace.

> **Status:** Foundation in active development. Integrations and production workflows are planned; they are not represented as live until implemented and tested.

## Product vision

Small teams often run their business across disconnected tools. KRYPTA connects those systems, reduces repetitive work, and makes operational performance easier to understand.

## Platform modules

| Module | Purpose | Planned capabilities |
| --- | --- | --- |
| Lead generation | Capture and qualify demand | Lead intake, enrichment hooks, source attribution |
| Sales pipeline | Move opportunities forward | Deals, stages, ownership, activity history |
| Email follow-ups | Consistent communication | Gmail connection, templates, sequences, send history |
| Business intelligence | Understand performance | KPI dashboards, conversion trends, revenue analytics |
| Customer support | Keep customer work visible | Requests, priorities, assignment and response tracking |
| Quotes & proposals | Manage commercial proposals | Quotes, line items, status, expiry and follow-up |
| Marketing analytics | Track campaign outcomes | Channels, spend, leads and attribution |
| Management reports | Deliver operational visibility | Scheduled summaries, exports and KPI snapshots |

## Planned integrations

- **HubSpot:** contacts, companies, deals and CRM activity.
- **Gmail:** customer communication and follow-up workflows.
- **Zapier webhooks:** event-driven connections to external tools.
- **Google Sheets:** reporting exports and spreadsheet analysis.

Each integration will include secure credential handling, connection state, sync history, actionable errors and safe retries. Demo mode will be clearly distinguished from live connected data.

## Technology

| Layer | Technology |
| --- | --- |
| Frontend | JavaScript, React, Vite |
| UI | HTML5, CSS3, Tailwind CSS as the component system develops |
| Backend | Python, FastAPI |
| Data | PostgreSQL, SQL |
| Tests | Pytest, Vitest, Playwright |
| Automation | Python services and scheduled jobs |
| Configuration | Environment variables, YAML and JSON |
| CI/CD | GitHub Actions |
| Deployment target | Render |

**This repository intentionally uses JavaScript, not TypeScript.**

## Getting started

Requirements: Node.js 20+ and Python 3.11+. PostgreSQL will be required when persistence is introduced.

1. Copy `.env.example` to `.env`; never commit real credentials.
2. Start the API:

```bash
cd apps/api
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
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

4. Run backend tests:

```bash
cd apps/api
pytest
```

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
