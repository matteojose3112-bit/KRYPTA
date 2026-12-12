# KRYPTA v1 Maintenance Baseline

## What “maintenance mode” means

KRYPTA is feature-complete enough for a portfolio v1 when the implemented CRM, revenue, customer operations, analytics, manual Gmail and one-way HubSpot workflows are stable, tested and deployable. At that point, pause new feature development. Accept only bug fixes, dependency/security updates, reliability work and small usability improvements unless a new product scope is deliberately approved.

Maintenance mode does not mean production-ready by default. The codebase and CI can be ready while hosting, credentials, independent review and recovery drills still require operator action.

## Delivered baseline

- React + Vite JavaScript client, FastAPI/Python API and separate durable worker.
- Workspace-scoped CRM, pipeline, companies/contacts, support tickets, quotes, campaigns and analytics.
- Session-bound access tokens, rotating/revocable refresh sessions, Argon2 password hashing and one-time verification/recovery tokens.
- Database-backed throttling for authentication, recovery, registration and sensitive integration actions.
- HubSpot one-way imports with checkpoints, field ownership safeguards and retries; outbound sync remains disabled.
- Gmail OAuth, encrypted credentials, manual sends, templates and send history.
- Structured request/worker logs, request correlation, API liveness/database readiness, worker heartbeats and workspace queue metrics.
- API tests (114 passing), migrations, production frontend build and two Chromium Playwright browser workflows in GitHub Actions.
- Internal authorization/tenant-isolation review, documented operations/security runbooks, private vulnerability reporting and weekly Dependabot updates.

## Remaining launch gates

These are the final substantial items before declaring the v1 maintenance baseline complete:

1. **Staging deployment:** provision the API, web client, PostgreSQL and separate worker on the selected hosting platform; configure domains, HTTPS, CORS and secrets.
2. **Real email delivery:** configure SMTP and test registration verification, password reset and resend behavior end to end.
3. **Expanded browser suite:** add workspace-switch/role permission, email verification and integration failure/retry browser scenarios. Registration, lead creation and company/contact directory smoke tests are now covered.
4. **Independent security review:** obtain a review beyond the internal route-by-route assessment; resolve findings before handling real customer data.
5. **Operational monitoring:** connect structured logs and health/queue metrics to platform dashboards and alerts for API errors, stale workers, queue backlog and dead-letter growth.
6. **Recovery proof:** perform a PostgreSQL backup and restore drill in a separate recovery environment, and verify the provider encryption keys can be recovered from managed secret storage.
7. **Release drill:** exercise a staging release, migration compatibility check, smoke test and application rollback procedure.

Some of these gates need hosting access, provider credentials, domains, SMTP details or operator decisions that are not stored in the repository. Do not invent these values or enable production integrations with placeholder secrets.

## Deliberately deferred product scope

These are future product expansions, not blockers for a stable maintenance v1 unless the product scope changes:

- HubSpot outbound/bidirectional sync (must remain disabled until conflict and field-ownership controls are implemented and reviewed).
- Zapier-compatible webhooks and Google Sheets integration.
- Automated Gmail sequences, scheduled sends, attachments and cancellation/suppression controls.
- Scheduled management reports, historical conversion cohorts, forecasting and multi-touch attribution.
- Customer-facing quote acceptance links and PDF proposals.
- Additional identity matching, such as phone-based lead matching.

## Routine maintenance cadence

- On every change: keep CI green, review the diff and update the changelog/roadmap.
- Weekly: review and merge safe Dependabot updates after CI passes.
- Monthly: review dependency/security advisories, failed jobs, rate-limit trends, API errors and stale worker alerts.
- On the operator-defined backup schedule: verify backup completion and periodically restore to an isolated database.
- Before each release: apply migrations in staging, run browser smoke tests, verify health checks and record the deployed commit SHA.
- After any security incident or credential exposure: rotate affected secrets/tokens, review access and preserve relevant logs.

When all launch gates above have been completed and recorded, KRYPTA can move to maintenance mode without continuing the optional product-expansion backlog.
