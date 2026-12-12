# KRYPTA Roadmap

A phase is complete only when its behavior, tests, documentation and operational requirements are in place. Planned items are not claims of existing functionality. The v1 scope freeze and final launch gates are defined in [docs/MAINTENANCE_BASELINE.md](MAINTENANCE_BASELINE.md).

## Phase 0 — Product and repository foundation
**Status: Complete**
- [x] Establish product identity and repository.
- [x] Document product vision, architecture direction and roadmap.
- [x] Create React + Vite JavaScript application shell.
- [x] Create FastAPI application and health endpoint.
- [x] Add backend tests and GitHub Actions CI.
- [x] Add SQLAlchemy persistence foundation and Alembic migration tooling.
- [x] Add local SQLite quick-start and PostgreSQL configuration.

## Phase 1 — Core platform
**Status: Core platform delivered; operational hardening remains**
- [x] Define user accounts and registration/login.
- [x] Implement signed bearer-token authentication and current-user endpoint.
- [x] Define workspaces, memberships and owner/admin/member/viewer roles.
- [x] Implement workspace creation, switching and member administration.
- [x] Enforce workspace isolation on lead and deal access.
- [x] Add lead creator/assignee ownership and activity history.
- [x] Add audit events for lead and deal lifecycle changes.
- [x] Add API tests for authentication, role permissions, tenant isolation and CRM flows.
- [x] Add rotating refresh tokens in HttpOnly cookies and database-backed session revocation.
- [x] Add one-time email verification and password reset tokens with expiry.
- [x] Add shared database-backed throttling for login, registration, recovery, verification resend and sensitive integration actions.
- [x] Add production configuration guards for HTTPS, JWT strength, SMTP and mandatory email verification.
- [x] Add structured JSON request/worker logging and request correlation.
- [x] Configure weekly Dependabot updates for Python, npm and GitHub Actions dependencies.
- [x] Add a private vulnerability-reporting policy in SECURITY.md.
- [x] Complete internal authorization and tenant-isolation route review.
- [ ] Complete independent security review and expanded browser end-to-end coverage.
- [x] Add dashboard API tests for persisted KPI calculations, date filters and workspace isolation.

## Phase 2 — CRM and revenue workflow
**Status: CRM core delivered; integration expansion remains planned**
- [x] Implement workspace-specific pipeline stages.
- [x] Implement deal creation, listing, editing, stage movement and deletion.
- [x] Link deals to leads and assign deal owners.
- [x] Build sales pipeline board and workspace team UI.
- [x] Add workspace-scoped company and contact records with searchable CRUD, company association, duplicate protection and audit events.
- [x] Link companies and contacts to leads and deals with workspace validation and customer timeline coverage.
- [x] Extend company/contact links to support tickets and quotes with workspace-scoped validation.
- [x] Add workspace-scoped company/contact duplicate candidates and owner/admin merge operations that preserve lead, deal, ticket, quote and contact relationships.
- [x] Add review UI for duplicate candidates with explicit confirmation and preserved-history explanations.
- [x] Add merge previews with linked-record counts, field inheritance decisions and blocking conflict checks.
- [x] Add exact-email lead duplicate detection and owner/admin merges that preserve linked CRM records and activity history.
- [ ] Expand lead matching with phone-based identity signals and configurable source attribution.
- [x] Add HubSpot OAuth authorization with workspace-scoped encrypted token storage.
- [x] Add automatic access-token refresh and connection status.
- [x] Import HubSpot contacts and deals with remote-ID mapping, resumable pagination and sync history.
- [x] Add durable one-way HubSpot sync jobs, bounded retries and resumable import progress.
- [ ] Add separately scoped outbound sync only after explicit field ownership and conflict policy review.

## Sprint 11 — Customer & Company Management
**Status: Complete — delivered and CI-verified**
- [x] Workspace-scoped company and contact CRUD, search, company association and audit history.
- [x] Link company/contact identities to leads, deals, support tickets and quotes with workspace validation.
- [x] Preserve linked records when company/contact records are deleted or merged.
- [x] Detect company and contact duplicates with normalized identity signals and explainable confidence.
- [x] Preview merges with linked-record counts, field inheritance decisions and blocking conflicts.
- [x] Review and confirm merges in the Companies & Contacts UI.
- [x] Verify API tests, frontend production build and database migrations in CI.
- [x] Final verification: 90 API tests passed; React build and migrations passed in GitHub Actions run #331.

## Sprint 12 — Integration Reliability & Sync
**Status: Complete — durable one-way sync, field ownership safeguards and progress UI delivered; outbound-sync safety review documented**
- [x] Backend checkpoint: GitHub Actions run #349 — 94 API tests passed; React production build and Alembic migrations passed, including local field-clear ownership regression coverage.
- [x] Integrations UI checkpoint: GitHub Actions run #341 — API tests and React production build passed.
- [x] Move HubSpot imports from request-bound execution into the durable background job system.
- [x] Prevent concurrent syncs for the same workspace/provider and make sync dispatch idempotent with an active-run database constraint.
- [x] Add bounded five-attempt retry/backoff, recoverable failure states and owner/admin retry controls.
- [x] Persist contact/deal import counts and current-object progress; commit contact cursors before deal import so retries resume safely; expose status and retry history.
- [x] Persist per-field HubSpot snapshots; update fields only while their local values still match the last imported snapshot, fill blank fields on legacy records, and yield ownership permanently to local edits.
- [x] Show queued/running sync progress in the Integrations UI and allow owners/admins to retry failed runs.
- [x] Review future outbound-sync requirements and document the required object/field allowlists, source-of-truth rules, loop prevention, idempotency, audit, permission and partial-failure safeguards; keep outbound sync deferred and disabled.
- [x] Add failure-injection, retry/dead-letter, duplicate-dispatch tests; verify workspace-scoped sync history and run access.
- [x] Constrain both contact and deal remote-object mapping resolution to the active workspace; add regression tests proving corrupted mappings cannot mutate another workspace's lead or deal.
- [x] Keep one-way import as the only enabled direction until conflict rules and outbound scopes are verified.
- [x] Document the HubSpot import field map, ownership contract, recovery behavior and explicit outbound-sync exclusions in docs/integrations/hubspot-sync.md.


## Sprint 13 — Production Readiness & Observability
**Status: In progress — core observability, abuse controls and internal security hardening delivered; external launch gates remain**
- [x] Add structured JSON request and worker logging; API request IDs are validated, returned in responses and exposed through CORS. Logs use route templates and omit query strings, headers and bodies.
- [x] Add database-backed limits for login, password recovery, verification resend, registration, HubSpot sync/retry and manual Gmail sends, with Retry-After responses.
- [x] Complete an internal authorization/tenant-isolation route review; document role policy and residual independent-review gates in docs/SECURITY_REVIEW.md.
- [x] Add a Chromium Playwright smoke test for browser registration, lead creation and sign-out; run it in GitHub Actions.
- [ ] Expand browser end-to-end coverage for email verification, workspace permissions, broader CRM lifecycle and integration failure/retry paths.
- [x] Add API liveness (`/health`) and database readiness (`/ready`) endpoints with a 503 response when the database probe fails.
- [x] Add worker heartbeat persistence and a 60-second liveness endpoint; worker starts, periodic check-ins and graceful shutdown are recorded.
- [x] Add owner/admin workspace queue metrics for pending, running, succeeded and dead jobs, oldest pending timestamp and active worker count.
- [ ] Add platform-level API metrics, alerting and on-call routing.
- [x] Document PostgreSQL backup/restore, worker recovery, deployment and rollback procedures in docs/OPERATIONS.md.
- [x] Verify GitHub Actions run #467: 114 API tests, two Chromium browser workflows, Alembic migrations and React production build passed.
- [ ] Prepare staging deployment, secret configuration, rollback and incident runbooks.

## Phase 3 — Workflow and communication automation
**Status: Durable CRM automation queue and manual Gmail communication delivered; automated follow-up sequences remain planned**
- [x] Add workspace-scoped automation definitions with active/paused state.
- [x] Support lead-created, lead-status-changed, deal-created and deal-stage-changed triggers.
- [x] Add equality, inequality, membership and contains conditions.
- [x] Add allowlisted actions for activity logging, lead status updates and lead assignment.
- [x] Persist execution history, outcomes, errors and attempt counts; support retrying failed runs.
- [x] Add Automations workspace UI to create, pause, activate, delete and inspect rules and runs.
- [x] Move automation execution to a durable database-backed worker queue with bounded retries and dead-letter handling.
- [x] Add event-level idempotency keys and worker leases to protect against duplicate processing.
- [ ] Add per-rule execution limits and scheduled/time-delay steps.
- [x] Connect Gmail with workspace-scoped Google OAuth and encrypted token storage.
- [x] Build workspace-scoped reusable email templates.
- [ ] Build automated follow-up sequences.
- [x] Add controlled manual email sending from the connected workspace Gmail account.
- [x] Persist workspace-scoped outbound email history, delivery outcomes and ambiguous-send states.
- [x] Persist workspace-scoped send history, delivery outcomes and provider message IDs without storing message bodies.
- [ ] Add scheduling, cancellation and suppression controls.
- [x] Add queue inspection, bounded exponential retry, and owner/admin dead-letter retry controls.
- [ ] Add Zapier-compatible inbound and outbound webhooks.

## Phase 4 — Insight and reporting
**Status: Initial live analytics delivered; historical conversion/cohort analysis remains planned**
- [x] Define trusted KPI calculations and workspace-scoped aggregation queries.
- [x] Build the live workspace overview with 7-, 30-, 90-day and all-time filters.
- [x] Display pipeline value by currency, stage distribution, lead status, win rate and recent activity.
- [x] Add a workspace Analytics page with lead/deal creation trends, current lead-status funnel, source qualification rates and current pipeline-stage distribution.
- [x] Add 7-day, 30-day, 90-day and 12-month analytics windows with explicit metric definitions.
- [ ] Add historical status-transition conversion rates, closed-revenue timing and true acquisition cohorts (requires reliable historical event timestamps).
- [x] Add lead-to-campaign and lead-to-deal revenue attribution with currency-safe reporting.
- [ ] Add historical revenue attribution, forecasting and multi-touch models.
- [ ] Connect Google Sheets for controlled exports.
- [ ] Add scheduled management reports and delivery history.

## Phase 5 — Customer operations
**Status: Support ticket vertical slice delivered; commercial workflows remain planned**
- [x] Build workspace-scoped support intake, assignment, priority and status tracking.
- [x] Add ticket notes and ticket audit events to the shared workspace activity feed.
- [x] Build workspace-scoped quote records, decimal-safe line items and currency-specific totals.
- [x] Add draft editing, sent/approved/rejected lifecycle, validity dates and audit events.
- [ ] Add customer-facing acceptance links, proposal PDFs and expiry notifications.
- [x] Build workspace campaign management with channel, UTM metadata, budget, spend, status and date tracking.
- [x] Attribute leads to campaigns and report downstream deals, won revenue by currency, cost per lead and same-currency ROAS.
- [ ] Add automatic landing-page click/session capture, UTM ingestion and multi-touch attribution.
- [x] Add a workspace-scoped customer timeline across lead/deal/quote/ticket/campaign activity, ticket notes and outbound Gmail metadata.
- [ ] Add timeline coverage for campaign association history, customer identity resolution beyond explicit lead links, and customer-facing communications.

## Phase 6 — Hardening and launch
- [x] Complete internal authorization review and tenant-isolation regression tests.
- [x] Add database-backed rate limits for authentication, recovery and sensitive integration actions.
- [ ] Add inbound webhook verification, managed secret rotation and data-retention policies before enabling external webhooks.
- [x] Add Playwright Chromium browser coverage for registration, lead creation, company/contact management and sign-out.
- [ ] Expand browser coverage for workspace permissions, email verification and integration failure/retry paths.
- [x] Add structured logs, API/database/worker health checks, workspace queue metrics and backup/restore/deployment runbooks.
- [ ] Configure platform-level metrics/alerting and complete a real backup/restore drill.
- [ ] Configure a transactional email/SMTP provider and verify signup, email verification, password reset and delivery behavior.
- [ ] Apply the reviewed Render staging Blueprint, configure SMTP and validate API, frontend, database migrations and worker health. The Blueprint is committed at `render.yaml`, gates automatic deploys on passing CI, and has not been applied; no KRYPTA resources have been provisioned.
- [ ] Publish user documentation and a clearly labelled demo workspace.

## Delivery rules
- Prefer end-to-end vertical slices over disconnected screens.
- Keep provider credentials server-side.
- Every integration exposes connection state, last sync, actionable errors and retry behavior.
- Every KPI has a documented definition and tested calculation.
- Never mark a feature complete based on UI appearance alone.
