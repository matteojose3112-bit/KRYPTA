# KRYPTA

**BUSINESS OPERATIONS PLATFORM** — Build smarter. Operate better.

KRYPTA is an integrated business operations and revenue automation platform. It brings customer relationships, sales execution, communication workflows, and business intelligence into one workspace.

> **Status:** Active development. The live workspace dashboard, CRM and sales pipeline, multi-workspace access controls, revocable sessions, email verification and password recovery flows, durable queued automation engine, HubSpot OAuth/import, and Gmail OAuth/manual email sending, reusable templates and outbound send history are implemented. Production email delivery requires SMTP configuration; HubSpot authorization requires app credentials. KRYPTA has not yet been deployed.

## Current functionality

- React + Vite dashboard using JavaScript (not TypeScript).
- FastAPI API with health endpoint and versioned JSON routes.
- Account registration and login with Argon2 password hashing.
- Short-lived JWT access tokens bound to persistent, revocable sessions.
- Rotating refresh credentials in HttpOnly cookies; only token hashes are stored in PostgreSQL.
- One-time email verification and password recovery links with expiry and single-use enforcement.
- Shared database-backed abuse limits for login, registration, password recovery, verification resend, HubSpot sync/retry and manual Gmail sends.
- Active session inventory, per-session revocation and sign-out-all controls.
- Multiple workspaces per user with workspace switching.
- Workspace memberships and owner, admin, member, and viewer roles.
- Workspace-scoped lead CRUD, search, filtering and assignment.
- First-class workspace-scoped company and contact records with searchable CRUD, company association, duplicate protection and audit history.
- Customer support desk with workspace-scoped tickets, customer details, lead linking, priority, status, member assignment and internal notes.
- Unified customer timeline combining lead/deal/quote/ticket/campaign activity, internal ticket notes and outbound Gmail send metadata using explicit lead links and exact email matching.
- Campaign management with channel/UTM metadata, budget and spend tracking, lead-level campaign association, and deal revenue attribution through linked leads.
- Quotes and proposals with workspace-scoped records, customer/lead association, editable draft line items, decimal-safe totals, currency isolation, validity dates and approval/rejection tracking.
- Lead audit history and workspace activity feed API.
- Live dashboard summary API with period filters, pipeline values by currency, lead status, win rate and recent workspace activity.
- Workspace-specific sales stages and deal CRUD.
- Sales pipeline UI with stage movement, lead linking, deal owner, amount and expected close date.
- Durable workspace-scoped job queue for automation execution with event idempotency, worker leases, bounded exponential retries, dead-letter controls and persistent worker heartbeat monitoring.
- Structured JSON API/worker logs with validated request IDs, API liveness/database readiness endpoints and worker health checks.
- Lead/deal lifecycle events enqueue automation jobs; supported actions include activity logging, lead status updates and lead assignment.
- HubSpot OAuth authorization, encrypted access/refresh token storage, automatic token refresh, durable one-way contact/deal import, workspace-scoped remote-ID mapping, field-ownership safeguards, progress tracking and sync history.
- Gmail OAuth with encrypted tokens, reusable workspace templates, manual plain-text sending and outbound history.
- Alembic migrations for CRM data, authentication sessions and one-time tokens, HubSpot/Gmail integration state, automation definitions/execution history, durable background jobs and customer support tickets.
- Pytest API tests and GitHub Actions CI for migrations, tests and production web build.

The overview dashboard now reads workspace-scoped KPIs, pipeline stage values, lead status and recent CRM activity from the configured database. It supports 7-, 30-, 90-day and all-time views; monetary totals are grouped by currency rather than incorrectly combining unlike currencies.

## Platform modules

| Module | Purpose | Planned capabilities |
| --- | --- | --- |
| Lead generation | Capture and qualify demand | Lead intake, enrichment hooks, source attribution |
| Sales pipeline | Move opportunities forward | Deals, stages, ownership, activity history |
| Email follow-ups | Consistent communication | Gmail connection, manual sending, reusable templates and send history delivered; sequences planned |
| Business intelligence | Understand performance | Live KPI dashboard and workspace analytics delivered; historical conversion cohorts and revenue attribution planned |
| Customer support | Keep customer work visible | Support intake, priorities, assignment, status tracking and internal notes delivered; SLA policies and response-time reporting planned |
| Quotes & proposals | Manage commercial proposals | Workspace-scoped quotes, line items, currency-safe totals, draft editing, sent/approved/rejected/expired lifecycle and validity dates delivered; customer-facing acceptance links and PDF generation planned |
| Workflow automation | Automate repeatable CRM work | Event triggers, conditions, allowlisted actions, execution history and retries |
| Marketing analytics | Track campaign outcomes | Workspace campaigns, UTM metadata, spend, lead association and deal revenue attribution delivered; click/session capture and multi-touch models planned |
| Management reports | Deliver operational visibility | Scheduled summaries, exports and KPI snapshots |

## Integrations

- **HubSpot:** OAuth connection and one-way import of contacts into Leads and deals into the sales pipeline are implemented. The integration imports up to 1,000 records per object per run, resumes pagination on the next run, tracks remote object IDs to avoid duplicate imports, refreshes access tokens, and records sync runs. It does not yet push KRYPTA edits back to HubSpot.
- **Gmail:** workspace-scoped Google OAuth connection, encrypted access/refresh token storage, automatic access-token refresh, connected-account status, and manual plain-text email sending are implemented. OAuth requires a Google Cloud OAuth client, enabled Gmail API, the `openid email` and `gmail.send` scopes, and a Fernet encryption key. Automated follow-up sequences, attachments and send scheduling remain planned.
- **Zapier webhooks:** event-driven connections to external tools.
- **Google Sheets:** reporting exports and spreadsheet analysis.

## Technology

| Layer | Technology |
| --- | --- |
| Frontend | JavaScript, React, Vite |
| Backend | Python, FastAPI |
| Authentication | Argon2 password hashing, short-lived JWT access tokens, rotating HttpOnly refresh cookies, database-backed revocation |
| ORM & migrations | SQLAlchemy 2, Alembic |
| Database | PostgreSQL (SQLite for local quick-start and tests) |
| Tests | Pytest |
| CI/CD | GitHub Actions |
| Deployment target | Render |

## Getting started

Requirements: Node.js 20+ and Python 3.11+. PostgreSQL is recommended; SQLite is supported for a local quick-start.

1. Copy `.env.example` to `.env`. For SQLite, set `DATABASE_URL=sqlite:///./krypta.db`. For PostgreSQL, use the connection string in `.env.example` and create the database first. Set `JWT_SECRET` to a unique random secret (at least 32 characters) before deploying.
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

API liveness: http://localhost:8000/api/v1/health  
Database readiness: http://localhost:8000/api/v1/ready  
Worker health: http://localhost:8000/api/v1/health/worker (HTTP 503 until a worker has checked in)  
Interactive docs: http://localhost:8000/docs

3. In another terminal, start the web client:

```bash
cd apps/web
npm install
npm run dev
```

The Vite app runs at http://localhost:5173 and proxies `/api` to the local API. Register the first account from the app to create an owner account and its initial workspace.

4. Start a separate worker from `apps/api` with `python -m app.worker`. Keep it running alongside the API; queued automation rules will wait until a worker is available.
5. Run backend tests from `apps/api` with `pytest`.
6. For backup, restore, worker recovery and deployment procedures, see [docs/OPERATIONS.md](docs/OPERATIONS.md).

### Connect Gmail

1. In Google Cloud Console, create or select a project and enable the **Gmail API**.
2. Configure the OAuth consent screen. Add the `openid`, `email` and Gmail send scope `https://www.googleapis.com/auth/gmail.send`. Add test users while the consent screen is in testing mode; publish/verify the app as required by Google's OAuth policy before broad external use.
3. Create an OAuth client ID for a Web application. Add the exact authorized redirect URI `http://localhost:8000/api/v1/integrations/gmail/callback`; use the public API callback URL in deployed environments.
4. Generate a dedicated Fernet key with `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`.
5. Set `GMAIL_CLIENT_ID`, `GMAIL_CLIENT_SECRET`, `GMAIL_REDIRECT_URI`, `GMAIL_SCOPES`, and `GMAIL_TOKEN_ENCRYPTION_KEY` in the API environment. Keep the encryption key private and backed up; losing it makes stored Gmail tokens unreadable.
6. Apply migrations with `alembic upgrade head`, restart the API, sign in as a workspace owner/admin, open Gmail, and connect the Google account.

KRYPTA requests only Gmail send access plus OpenID email identity. Sending is manual and immediate from the Gmail page. Workspace-scoped reusable templates and outbound send history are implemented; attachments, automated sequences, scheduling and cancellation remain planned. Disconnect attempts Google's token revocation and always removes the locally stored credentials.
### Connect HubSpot

1. Create a HubSpot developer app and enable OAuth with contact read and deal read scopes.
2. Add the exact callback URL `http://localhost:8000/api/v1/integrations/hubspot/callback` to the app's allowed redirect URLs. For deployed environments, use the public API URL instead.
3. Generate a Fernet key with `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`.
4. Set `HUBSPOT_CLIENT_ID`, `HUBSPOT_CLIENT_SECRET`, `HUBSPOT_REDIRECT_URI`, `HUBSPOT_SCOPES`, and `HUBSPOT_TOKEN_ENCRYPTION_KEY` in the API environment. Keep the encryption key backed up and private; losing it makes stored HubSpot tokens unreadable.
5. Restart the API, sign in as a workspace owner/admin, open Integrations, connect HubSpot, then run a sync.

HubSpot uses its date-versioned OAuth token endpoint. Provider tokens stay on the API and are never returned to the browser.

## API overview

All application routes are under `/api/v1`. Authenticated routes require `Authorization: Bearer <token>`. Workspace-aware routes accept an `X-Workspace-ID` header only when it matches the workspace bound to the access token. Use the workspace-switch endpoint to change context; it revokes the previous session and issues a new token.

| Method | Endpoint | Purpose |
| --- | --- | --- |
| GET | `/health` | API process liveness check |
| GET | `/ready` | Database readiness check |
| GET | `/health/worker` | Background worker heartbeat status |
| POST | `/auth/register` | Register user, create workspace and owner membership |
| POST | `/auth/login` | Authenticate and issue access token + refresh cookie |
| POST | `/auth/refresh` | Rotate refresh cookie and issue a new access token |
| POST | `/auth/logout` | Revoke current refresh session |
| POST | `/auth/logout-all` | Revoke all active sessions |
| GET | `/auth/sessions` | List active sessions |
| DELETE | `/auth/sessions/{id}` | Revoke a selected session |
| POST | `/auth/verify-email` | Verify a one-time email token |
| POST | `/auth/resend-verification` | Resend verification instructions |
| POST | `/auth/forgot-password` | Request a password reset link |
| POST | `/auth/reset-password` | Set a new password and revoke all sessions |
| GET | `/auth/me` | Current user |
| POST | `/auth/select-workspace` | Issue token for another membership |
| GET / POST | `/workspaces` | List or create workspaces |
| GET / POST | `/workspaces/{id}/members` | List or add existing users |
| PATCH / DELETE | `/workspaces/{id}/members/{user_id}` | Change role or remove member |
| GET / POST | `/leads` | List/search/filter or create leads |
| GET / PATCH / DELETE | `/leads/{id}` | Retrieve, update or delete a lead |
| GET | `/activity` | Workspace activity feed |
| GET | `/dashboard/summary?period=30d` | Workspace KPI summary (`7d`, `30d`, `90d`, `all`) |
| GET | `/dashboard/analytics?period=30d` | Lead/deal trends, current lead funnel, source qualification and pipeline stages (`7d`, `30d`, `90d`, `12m`) |
| GET | `/activity/leads/{id}` | Lead activity history |
| GET | `/customers/leads/{id}/timeline` | Unified customer history across linked CRM records, ticket notes and exact-recipient Gmail metadata |
| GET | `/pipeline/stages` | Workspace pipeline stages |
| GET / POST | `/tickets` | List or create workspace support tickets |
| GET / POST | `/quotes` | List or create workspace quotes with line items |
| GET / PATCH | `/quotes/{id}` | Retrieve or edit a draft quote and its line items |
| POST | `/quotes/{id}/decision?decision=approved` | Record customer approval or rejection for a sent quote |
| GET / POST | `/campaigns` | List or create workspace campaigns with channel, UTM metadata, budget and spend |
| GET / PATCH | `/campaigns/{id}` | Retrieve or update a campaign |
| GET | `/campaigns/{id}/performance` | Report attributed leads, qualified leads, deals, won revenue by currency, CPL and currency-safe ROAS |
| GET / PATCH | `/tickets/{id}` | Retrieve or update ticket status, priority, assignment and details |
| GET / POST | `/tickets/{id}/comments` | List or add ticket notes |
| GET / POST | `/deals` | List or create opportunities |
| PATCH / DELETE | `/deals/{id}` | Update or delete an opportunity |
| GET / POST | `/automations` | List or create workspace automation rules |
| PATCH / DELETE | `/automations/{id}` | Update, pause, activate or delete a rule |
| GET | `/automations/runs` | List recent automation executions |
| POST | `/automations/runs/{id}/retry` | Requeue a failed execution |
| GET | `/automations/queue` | Inspect queued and dead-letter jobs (owner/admin) |
| GET | `/automations/metrics` | View workspace queue depth, oldest pending job and active worker count (owner/admin) |
| POST | `/automations/queue/{id}/retry` | Retry a dead-letter job (owner/admin) |
| GET | `/integrations/gmail/status` | Read workspace Gmail connection status |
| GET | `/integrations/gmail/connect` | Start Google OAuth authorization (owner/admin) |
| GET | `/integrations/gmail/callback` | Google OAuth redirect callback |
| POST | `/integrations/gmail/send` | Send a plain-text email from the connected workspace inbox |
| GET | `/integrations/gmail/history` | List workspace-scoped outbound email history |
| GET / POST | `/integrations/gmail/templates` | List or save reusable email templates |
| DELETE | `/integrations/gmail/templates/{id}` | Delete a workspace email template |

| DELETE | `/integrations/gmail/disconnect` | Remove stored Gmail credentials (owner/admin) |
| GET | `/integrations/hubspot/status` | Read workspace connection status |
| GET | `/integrations/hubspot/connect` | Create OAuth authorization URL (owner/admin) |
| GET | `/integrations/hubspot/callback` | OAuth redirect callback |
| POST | `/integrations/hubspot/sync` | Import contacts and deals (owner/admin) |
| GET | `/integrations/hubspot/sync-runs` | List sync history |
| DELETE | `/integrations/hubspot/disconnect` | Remove stored connection and attempt remote revocation (owner/admin) |

Lead statuses: `new`, `contacted`, `qualified`, `disqualified`. Leads can optionally link to a workspace campaign; attributed deals inherit campaign association through their linked lead. Workspace roles: `owner`, `admin`, `member`, `viewer`. Viewers have read-only CRM access; members can edit CRM records; admins can manage team members; owners retain ownership controls.

## Security and production readiness

KRYPTA enforces workspace membership on CRM reads and writes, validates cross-workspace references, and hashes passwords with Argon2. Access tokens are short-lived and held in browser session storage. Refresh credentials are random, rotated on use, delivered in HttpOnly cookies, and stored only as SHA-256 hashes. Authenticated requests check the associated session record, so revoked sessions lose access immediately.

Email verification and password recovery use single-use, expiring tokens stored as hashes. Authentication, registration, password recovery, verification resend, HubSpot sync/retry and manual Gmail sends use shared database-backed rate limits. HMAC-derived identity buckets are stored instead of raw IP/account identifiers. API and worker logs are structured JSON; request IDs are returned in the `X-Request-ID` header. Separate liveness, database readiness and worker heartbeat checks expose service health. Password reset revokes all active sessions. The Account security screen lets a user inspect active sessions and revoke individual sessions or all devices.

Production startup requires a unique JWT secret of at least 32 characters, access tokens no longer than 30 minutes, mandatory email verification, configured SMTP delivery, an HTTPS web URL and HTTPS-only CORS origins. Email delivery is implemented but is not active until a real SMTP relay is configured. Set `APP_ENV=production`, `REQUIRE_EMAIL_VERIFICATION=true`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_FROM_EMAIL`, and the matching `CORS_ORIGINS` / `WEB_APP_URL`. SMTP username/password are optional for relays that do not require authentication. The refresh cookie is Secure and SameSite=None in production for cross-origin deployments; the API validates browser Origin on cookie-based refresh/logout requests. Development uses SameSite=Lax.

This remains an early-stage application, not a security certification. Internal route/tenant review is documented in [docs/SECURITY_REVIEW.md](docs/SECURITY_REVIEW.md); operational recovery steps are in [docs/OPERATIONS.md](docs/OPERATIONS.md). An independent security review, completed browser end-to-end suite, real staging deployment, alerting and an exercised backup/restore drill remain launch gates before handling sensitive customer data. Workspace member addition currently supports users who have already registered.

## Render staging deployment

A Render Blueprint is provided at [render.yaml](render.yaml). It defines a staging PostgreSQL database, a Python API service that builds and serves the React/Vite frontend from the same origin, and a separate background worker. The API normalizes Render's PostgreSQL connection URL for psycopg 3 and runs Alembic migrations before starting.

The Blueprint is configured to deploy only after linked CI checks pass. It is prepared for review; it has **not** been applied and no KRYPTA hosting resources have been created. The worker uses a paid Starter instance; the free staging database is temporary (Render's free PostgreSQL instances expire after 30 days), and the free API may sleep when idle. Review current pricing and the generated Blueprint plan before approval. Configure a real SMTP relay and switch email verification on before testing account recovery or considering production use. Keep OAuth integrations disconnected until their redirect URLs and credentials are configured.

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
- [Security review](docs/SECURITY_REVIEW.md)
- [Operations runbook](docs/OPERATIONS.md)
- [v1 maintenance baseline](docs/MAINTENANCE_BASELINE.md)
- [Security policy](SECURITY.md)

## Contact

For project inquiries, collaboration, or professional opportunities, contact **Matteo** at [Matteo.jose3112@gmail.com](mailto:Matteo.jose3112@gmail.com).

## License

MIT. See [LICENSE](LICENSE).
