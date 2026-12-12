# Architecture

## Direction

KRYPTA is a **modular monolith** with a separately deployable React client, FastAPI API and durable Python worker. PostgreSQL is the shared persistence layer. This keeps operations straightforward while preserving domain boundaries.

```text
Browser -> React + Vite (apps/web)
             | HTTPS / JSON + bearer token
             v
          FastAPI (apps/api)
             |
             +-- Authentication and workspace authorization
             +-- CRM: leads, companies, contacts and activity
             +-- Revenue: pipeline stages, deals and quotes
             +-- Customer operations: tickets and customer timeline
             +-- Marketing: campaigns and attribution
             +-- Dashboard: workspace-scoped KPI aggregation
             +-- Integration adapters
             |     +-- HubSpot OAuth, token refresh and one-way CRM import
             |     +-- Gmail OAuth, encrypted tokens, templates and manual sending
             +-- Automation services and durable job dispatch
             |
             v
          PostgreSQL
             ^              ^
             |              |
        FastAPI API     Python worker (apps/api)
                           |
                           +-- Durable automation jobs
                           +-- HubSpot sync jobs and checkpoints

External providers:
  +-- HubSpot API (contacts/deals read-only import)
  +-- Gmail API (send-only scope)
  +-- Zapier webhooks (planned)
  +-- Google Sheets API (planned)
```

## Domain model

- **User:** globally unique email, Argon2 password hash, active flag and email verification state.
- **Auth session:** workspace-bound refresh session with hashed rotating credential, expiry and revocation timestamp.
- **Auth token:** hashed, single-use email-verification or password-reset token with expiry.
- **Auth attempt:** hashed IP/account throttle bucket and attempt timestamp.
- **Workspace:** isolated business context owned by one or more memberships.
- **Membership:** user/workspace join with owner, admin, member or viewer role.
- **Lead, company and contact:** workspace-scoped customer records with validated relationships, duplicate review and audit history.
- **Pipeline stage and deal:** workspace-specific sales stages and opportunities, optionally linked to leads and customer records.
- **Ticket and quote:** workspace-scoped support work and commercial proposals with lifecycle history.
- **Campaign:** workspace marketing activity with UTM metadata, spend and lead/deal attribution.
- **Activity and customer timeline:** workspace-scoped CRM events, support notes and outbound email metadata.
- **Background job:** durable automation or integration work with idempotency key, lease, retry state and execution metadata.
- **Worker heartbeat:** per-process status and last check-in timestamp used to detect stale or stopped workers.
- **HubSpot connection and object map:** encrypted per-workspace OAuth credentials plus workspace-scoped remote-ID mappings and per-field import snapshots.
- **Gmail connection, template and send record:** encrypted per-workspace OAuth credentials, reusable templates and outbound metadata without stored message bodies.

## Authentication and authorization

- Registration creates a user, workspace, owner membership and default pipeline stages.
- Login issues a short-lived signed JWT access token bound to a persistent session and active workspace.
- Refresh credentials are random, HttpOnly cookies; only their SHA-256 hashes are persisted. Refresh rotates the credential.
- Every authenticated request checks the backing session for revocation and expiry; logout and password reset invalidate sessions immediately.
- Workspace switching verifies membership, revokes the prior session and issues a new workspace-bound session.
- Email verification and password recovery use hashed, expiring, single-use tokens delivered through SMTP. Production requires verified email.
- Workspace-aware API dependencies require the selected workspace to match the workspace-bound access token; switching verifies membership, revokes the prior session and issues a new token.
- Viewer is read-only; member can edit CRM; admin can manage team membership; owner has full workspace control.
- CRM queries always constrain by the authorized workspace. Foreign-workspace records are not disclosed.
- Passwords are hashed with Argon2. JWT signing secret is configured via environment and production mode rejects the development default.

The browser stores only the short-lived KRYPTA access token in session storage; the refresh credential is HttpOnly. Login throttling uses database records so limits apply across API workers. HubSpot and Gmail provider tokens are encrypted at rest with dedicated Fernet keys and never returned to the browser.

## Boundaries

- **Web client:** presentation and API consumption. It never stores provider secrets.
- **API layer:** validation, authentication, authorization and HTTP contracts.
- **Domain layer:** business rules for CRM, sales, customers, support, quotes, campaigns and reporting.
- **Integration adapters:** provider authentication, API clients, normalization and error mapping.
- **Automation and worker layer:** durable event processing, retries, dead-letter handling, integration sync and persisted worker heartbeats.
- **Persistence:** PostgreSQL schema, Alembic migrations and workspace-scoped query boundaries.

## API conventions

- Prefix application endpoints with `/api/v1`.
- Expose separate API liveness, database readiness and background-worker health checks.
- Use JSON request and response bodies.
- Authenticated endpoints use bearer tokens.
- Workspace-aware endpoints accept `X-Workspace-ID`, which is checked against membership; the token's workspace is the default.
- Validate cross-workspace relationships before writes.
- Record CRM changes in the activity stream without logging credentials or sensitive message bodies.
- Dashboard aggregation must apply the authorized workspace to every source query and must keep monetary totals separated by currency.
- HubSpot OAuth uses the date-versioned token endpoint; provider tokens never leave the API.
- HubSpot sync uses remote-ID mappings and bounded pagination; initial sync is one-way into KRYPTA. Field ownership snapshots prevent imports from overwriting locally edited fields.
- Gmail access is limited to the configured send scope; message bodies are not persisted in outbound history.

## Security baseline

- Keep OAuth tokens and API keys server-side.
- Load secrets from environment variables or a managed secret store.
- Apply workspace authorization on every data access path.
- Keep access tokens short-lived and bind them to server-side revocable sessions.
- Rotate refresh credentials and store only token hashes.
- Use single-use, expiring password reset and email verification tokens.
- Rate-limit authentication, recovery and integration-sensitive actions using shared database persistence, not process-local memory.
- Require HTTPS, Secure/HttpOnly refresh cookies and configured email delivery in production.
- Verify inbound webhook signatures before accepting future webhook integrations.
- Use least-privilege provider scopes.
- Redact credentials and personal data from logs.
- Complete structured logging, broader rate limiting, retention, backups, end-to-end coverage and independent security review before production launch.

## Evolution

Do not split services prematurely. Extract a service only when scale, team ownership, security boundaries or independent release needs justify the added complexity.
