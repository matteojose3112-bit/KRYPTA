# KRYPTA Roadmap

A phase is complete only when its behavior, tests, documentation and operational requirements are in place. Planned items are not claims of existing functionality.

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
**Status: In progress**
- [x] Implement initial lead model, validation schemas and CRUD API.
- [x] Add migration for persisted leads.
- [x] Build lead list, create, search, status filtering, status update and delete UI.
- [x] Add lead lifecycle API tests.
- [ ] Define users, workspaces and memberships.
- [ ] Implement authentication, sessions and authorization boundaries.
- [ ] Enforce workspace isolation and add audit events.
- [ ] Add structured logging and production configuration validation.
- [ ] Add unit, integration and browser test foundations.

## Phase 2 — CRM and revenue workflow
- [ ] Implement company and contact management.
- [ ] Implement deals, pipeline stages, ownership and activity timeline.
- [ ] Add lead source attribution and deduplication rules.
- [ ] Add HubSpot authorization and scoped synchronization.
- [ ] Add conflict handling, idempotency, retries and sync history.

## Phase 3 — Communication automation
- [ ] Connect Gmail with secure OAuth token storage.
- [ ] Build email templates and follow-up sequences.
- [ ] Add scheduling, cancellation, suppression and send history.
- [ ] Add workflow event log and retry/dead-letter handling.
- [ ] Add Zapier-compatible inbound and outbound webhooks.

## Phase 4 — Insight and reporting
- [ ] Define trusted KPI calculations and aggregation queries.
- [ ] Build BI dashboards and date filters.
- [ ] Connect Google Sheets for controlled exports.
- [ ] Add scheduled management reports and delivery history.

## Phase 5 — Customer operations
- [ ] Build support intake, assignment, priority and status tracking.
- [ ] Build quote records, line items, approvals and expiry tracking.
- [ ] Build campaign tracking and channel attribution.
- [ ] Connect module activity to a shared customer timeline.

## Phase 6 — Hardening and launch
- [ ] Review authorization and tenant isolation.
- [ ] Add rate limits, webhook verification, secret rotation and retention policies.
- [ ] Add end-to-end tests for critical workflows and integration failures.
- [ ] Add observability, backups, deployment and rollback runbooks.
- [ ] Deploy staging on Render and validate production readiness.
- [ ] Publish user documentation and a clearly labelled demo workspace.

## Delivery rules
- Prefer end-to-end vertical slices over disconnected screens.
- Keep provider credentials server-side.
- Every integration exposes connection state, last sync, actionable errors and retry behavior.
- Every KPI has a documented definition and tested calculation.
- Never mark a feature complete based on UI appearance alone.