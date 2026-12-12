## 2026-12-12 — Render staging preparation

### Added
- Added a Render Blueprint for an isolated KRYPTA staging PostgreSQL database, API/web service and separate background worker.
- API now serves the built React/Vite app from the same origin, avoiding cross-origin API configuration for the staging frontend.
- Normalized Render PostgreSQL connection strings to the installed psycopg 3 SQLAlchemy driver.
- Added regression tests for both `postgres://` and `postgresql://` connection URL formats.
- Ensured unknown `/api/v1/*` paths return HTTP 404 rather than the React single-page-app fallback; added a regression test.
- Standardized the worker's Render auto-deploy trigger field.
- Gated both Render services on passing GitHub Actions checks before automatic deployment.

### Deployment status
- Blueprint is committed for planning and review only. It has not been approved or applied; no KRYPTA hosting resources have been created.
- The staging worker uses a paid Render Starter plan. The free PostgreSQL option is temporary (30-day expiry), and the free API can sleep when idle.
- SMTP delivery, email verification, OAuth redirect configuration, external monitoring and backup/restore drills remain launch gates.

---

# Changelog

## Sprint 12 — Completed
- Moved HubSpot sync dispatch to the durable background worker queue; API requests now return queued sync-run records.
- Added per-workspace active-run uniqueness, duplicate-dispatch protection, bounded retries/backoff, dead-letter states and owner/admin retry.
- Persisted per-object contact/deal progress and commit-safe pagination checkpoints so a retry can resume after completed contact import.
- Added per-field HubSpot snapshots: unchanged HubSpot-owned fields can update, blank legacy fields can be filled, and local edits transfer ownership to KRYPTA and are preserved.
- Updated Integrations UI for queued/running progress, per-object counts and failed-run retry.
- Kept sync one-way; no outbound writes are enabled.
- Reviewed future outbound-sync safeguards and documented the required object/field allowlists, source-of-truth rules, loop prevention, idempotency, audit, permissions and partial-failure handling. Bidirectional writes remain explicitly deferred.
- Added an operational contract documenting imported fields, ownership transitions, recovery behavior and the outbound-sync safety gate.
- Hardened both HubSpot contact and deal mapping resolution with workspace-scoped local-record lookups; added regression coverage for cross-workspace mapping corruption.
- Verified field-ownership and local-clear regression coverage in GitHub Actions run #349: 94 API tests passed; React production build and migrations passed.

## Sprint 11 — Completed
- Delivered workspace-scoped company/contact management and relationships across leads, deals, support tickets and quotes.
- Delivered normalized duplicate detection, explainable confidence scores, merge previews and relationship-preserving owner/admin merges.
- Verified with GitHub Actions run #331: 90 API tests passed; React production build and migrations passed.


All notable changes to KRYPTA are documented here. The format follows Keep a Changelog.

## Sprint 13 — In progress
- Added structured JSON logging for API requests and the background worker; request IDs are validated, echoed in responses and exposed to browser clients through CORS.
- Added regression tests for generated, accepted and rejected request IDs and browser header visibility.
- Verified GitHub Actions run #373: 100 API tests passed; Alembic migrations and React production build passed.
- Added a database-backed API readiness endpoint (`/api/v1/ready`) that returns 503 when the database probe fails; retained `/api/v1/health` as a process liveness check.
- Added readiness success and database-failure regression tests.
- Added persistent worker heartbeats, a 60-second worker health endpoint and tests for healthy and stale workers.
- Added PostgreSQL backup/restore, worker recovery, deployment and rollback procedures in docs/OPERATIONS.md.
- Added shared database-backed rate limits for registration, HubSpot sync/retry and Gmail manual sends; existing login and recovery limits remain in place. Limits return Retry-After and store HMAC-derived identities rather than raw IP/account identifiers.
- Added integration rate-limit regression tests.
- Enforced workspace-bound access-token context: changing X-Workspace-ID alone can no longer bypass the explicit session-rotating workspace switch; added regression coverage and updated dashboard isolation tests.
- Completed an internal route-by-route authorization/tenant-isolation review and documented the role matrix and residual gates in docs/SECURITY_REVIEW.md.
- Added a Playwright Chromium smoke test for browser registration, lead creation and sign-out, plus CI artifact retention for failed browser runs.
- Verified GitHub Actions run #417: 109 API tests passed, Alembic migrations and React production build passed, and the browser smoke test passed.
- Added owner/admin workspace queue metrics for pending, running, succeeded and dead jobs, oldest pending timestamp and active worker count; added role and metrics regression tests.
- Added bounded retention for HMAC-derived rate-limit attempts (two days) and stale worker heartbeats (30 days), with regression tests.
- Hardened worker health reporting so database outages return an explicit 503 readiness signal rather than an unhandled server error; added outage regression coverage.
- Added weekly Dependabot updates for Python, npm and GitHub Actions dependencies, plus a private vulnerability-reporting policy in SECURITY.md.
- Verified GitHub Actions run #467: 114 API tests passed, two Playwright Chromium browser workflows passed, Alembic migrations passed and the React production build passed.
- Remaining Sprint 13 work: expanded browser scenarios, platform-level metrics/alerting and staging validation; an independent security review remains a separate launch gate.

## [Unreleased]

### Added
- Durable asynchronous HubSpot sync jobs with workspace-level active-run uniqueness and duplicate-dispatch protection.
- HubSpot sync-run status, per-object imported counts, current-object progress and persisted pagination checkpoints.
- Bounded retry/backoff, terminal dead-letter state and owner/admin retry for failed HubSpot sync runs.
- Failure-injection, dead-letter/retry and duplicate-dispatch tests for HubSpot background sync.
- Normalize company domains (scheme, `www`, path and case), contact phone digits and identity text when generating duplicate candidates; return explainable match bases and confidence scores.\n- Workspace-scoped company and contact management with company profiles, searchable contact records, company association, case-insensitive duplicate protection, audit events and tenant-isolation tests.
- Alembic migration for companies and contacts, plus a responsive Companies & Contacts workspace screen.
- Workspace-scoped unified customer timeline API joining lead, deal, quote, ticket and linked campaign audit events, ticket notes, and outbound Gmail send metadata.
- Exact normalized lead-email matching for Gmail history; message bodies are not exposed or stored.
- API tests for linked timeline records, email isolation and unknown customer handling.
- Workspace-scoped campaign management with channel, UTM source/medium/campaign/content/term, landing page, budget, spend, status and date tracking.
- Lead-level campaign association with workspace validation and lead form campaign picker.
- Campaign performance reporting for attributed leads, qualification, linked deals, won revenue by currency, cost per lead and same-currency ROAS.
- Alembic migration and tests for campaign lifecycle, attribution, calculations and workspace isolation.
- Campaigns workspace UI for campaign creation/editing, status management and performance review.
- Workspace-scoped quotes and proposals with customer details, optional lead association, unique quote numbers and validity dates.
- Decimal-safe quote line items with server-calculated totals and one currency per quote.
- Draft quote editing, sent/approved/rejected/expired states, decision endpoint and workspace activity audit events.
- Quotes workspace UI with quote creation, line-item editor, totals preview, search, status filtering and proposal decision controls.
- Alembic migration and API tests for quote calculations, validation, lifecycle and workspace isolation.
- Workspace-scoped customer support tickets with priority, status, customer details, lead linking and member assignment.
- Ticket comments and audit events integrated into the shared workspace activity feed.
- Support desk UI with real ticket data, search, status filters, assignment, priority controls and request notes.
- Alembic migration and API tests for ticket lifecycle, validation and workspace isolation.
- Workspace-scoped analytics API with 7-day, 30-day, 90-day and 12-month lead/deal creation trends.
- Lead funnel by current status, lead-source qualification rates and pipeline-stage counts with currency-safe values.
- Responsive Analytics workspace page with trend visualization, source table, funnel, loading/error states and metric-definition notes.
- API tests for analytics aggregation, period validation, twelve-month bucket boundaries and workspace isolation.
- Workspace-scoped reusable Gmail email templates with duplicate-name protection and template deletion.
- Outbound Gmail send history with persisted recipient, subject, provider ID, success/failure state and ambiguous-delivery tracking.
- Integrations UI for selecting/saving templates and reviewing outbound email history.
- Workspace-scoped Gmail OAuth with OpenID account identification and the least-privilege Gmail send scope.
- Fernet-encrypted Gmail access/refresh tokens, automatic access-token refresh and connection status.
- Gmail send API and Integrations UI for connecting a workspace inbox and composing plain-text follow-ups.
- Google OAuth revocation on Gmail disconnect and API tests for token encryption, connection, sending and failures.
- Durable workspace-scoped background job queue with unique idempotency keys, worker leases and crash recovery.
- Dedicated Python worker process for queued CRM automation execution.
- Bounded five-attempt retry policy with exponential backoff and dead-letter state.
- Owner/admin queue inspection and dead-letter retry API.
- Tests for asynchronous automation dispatch and persisted queue metadata.
- Workspace-scoped automation rules with lead/deal event triggers, conditions, and allowlisted activity/status/assignment actions.
- Persisted automation execution history with success/skipped/failed states, error details, attempt counts and manual retry.
- Automations workspace interface for creating, pausing, activating, deleting and monitoring workflows.
- Event dispatch integrated into lead creation/status updates and deal creation/stage changes.
- Alembic migration for automation definitions and execution records.
- API tests for automation event execution, condition filtering and workspace scoping.
- Rotating refresh sessions stored as hashes, delivered through HttpOnly cookies, with current-session and all-session revocation.
- Short-lived access tokens bound to persistent sessions and checked against revocation on every authenticated request.
- One-time, expiring email verification and password-reset tokens with SMTP delivery.
- Password resets revoke all active sessions; workspace switching rotates and revokes the previous session.
- Database-backed login throttling by IP and account identifier with retry guidance.
- Account security screen for reviewing and revoking active sessions.
- Frontend recovery, verification and automatic access-token refresh flows.
- Production configuration guards requiring strong JWT secrets, HTTPS origins, HTTPS web URL, SMTP delivery and mandatory email verification.
- Workspace-scoped dashboard summary endpoint with period filters and real CRM KPI aggregation.
- Live overview UI for pipeline value by currency, open opportunities, lead counts, win rate, stage distribution, lead status and recent activity.
- Dashboard loading, error, retry and empty states with responsive layout.
- API tests for dashboard calculations, period validation and workspace isolation.
- HubSpot OAuth connection flow using HubSpot's date-versioned OAuth token endpoint.
- Fernet encryption for HubSpot access and refresh tokens at rest.
- Automatic HubSpot access-token refresh and connection status endpoint.
- Workspace-scoped HubSpot contact and deal import with idempotent remote object mapping and persisted pagination cursors.
- HubSpot sync-run history and integration management screen.
- Tests for HubSpot configuration, authorization URL generation and token encryption.
- Account registration and login with Argon2 password hashing.
- Signed JWT bearer authentication and authenticated current-user endpoint.
- Multi-workspace creation, membership listing, workspace switching and role management.
- Owner, admin, member and viewer role permissions.
- Workspace-scoped lead records with creator and optional assignee.
- Lead activity history and workspace activity feed.
- Workspace-specific pipeline stages seeded on workspace creation.
- Deal CRUD with stage, lead and owner validation.
- Sales pipeline UI with opportunity creation, stage movement and deal deletion.
- Authentication, team/access, lead ownership, activity and pipeline UI.
- Alembic migration for users, workspaces, memberships, ownership, stages, deals and activity.
- API tests for auth, roles, workspace isolation, lead history and deal lifecycle.

### Changed
- Added the Campaigns destination to workspace navigation and campaign attribution controls to lead creation.
- Added a documented customer timeline endpoint; timeline data is joined only through explicit lead relationships or exact recipient email matching within the active workspace.
- Added the Quotes & proposals destination to workspace navigation with API and responsive workspace UI.
- Added the Analytics destination to workspace navigation and documented the new analytics endpoint and metric semantics.
- Replaced the illustrative dashboard with workspace-scoped live CRM metrics and date filters.
- Updated README, architecture and roadmap to reflect the delivered dashboard and authentication/security foundation.
- API version updated to 0.6.0 with Sprint 3 automation endpoints.

### Security notes
- Short-lived access tokens are held in browser session storage; rotating refresh credentials are HttpOnly cookies and are stored only as hashes in the database.
- Session revocation is enforced by checking the session record on authenticated requests. Password reset revokes every active session.
- Email verification is mandatory in production; SMTP must be configured before deployment.
- Login throttling is database-backed and shared across API workers.
- Team members must already have a KRYPTA account before being added to a workspace.
- HubSpot OAuth connection, encrypted token storage, automatic refresh and one-way contacts/deals import are implemented. Live authorization requires app credentials.
- Gmail OAuth, reusable templates, manual sending and outbound history are implemented; Zapier webhooks and Google Sheets exports remain planned.
