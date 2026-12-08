# Architecture

## Direction

KRYPTA is a **modular monolith** with a separately deployable React client and FastAPI application. This keeps operations straightforward while preserving domain boundaries.

```text
Browser -> React + Vite (apps/web)
             | HTTPS / JSON + bearer token
             v
          FastAPI (apps/api)
             |
             +-- Authentication and workspace authorization
             +-- CRM: leads, ownership and activity
             +-- Revenue: pipeline stages and deals
             +-- Dashboard: workspace-scoped KPI aggregation and date windows
             +-- Integration adapters
             |     +-- HubSpot OAuth, token refresh and CRM import
             |     +-- Gmail OAuth, encrypted tokens and controlled email sending\n             |     +-- Zapier / Sheets (planned)
             +-- Automation services (planned)
             |
             v
          PostgreSQL
             +-- Gmail API (send-only scope)
             +-- HubSpot API (planned)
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
- **Lead:** workspace-scoped prospect with creator and optional assignee.
- **Pipeline stage:** workspace-specific ordered stage with probability and won/lost flags.
- **Deal:** workspace-scoped opportunity linked optionally to a lead, stage and owner.
- **Activity:** append-only workspace-scoped event for lead and deal changes.
- **Dashboard summary:** derived workspace-scoped metrics; pipeline amounts are grouped by currency and never summed across currencies.
- **HubSpot connection:** one encrypted OAuth installation per workspace.
- **HubSpot object map:** unique workspace/object/remote-ID mapping for idempotent imports.\n- **Gmail connection:** one encrypted Google OAuth account per workspace, with a send-only Gmail scope and refresh-token lifecycle.
- **Integration sync run:** status, counts and errors for each import execution.

## Authentication and authorization

- Registration creates a user, workspace, owner membership and default pipeline stages.
- Login issues a short-lived signed JWT access token bound to a persistent session and active workspace.
- Refresh credentials are random, HttpOnly cookies; only their SHA-256 hashes are persisted. Refresh rotates the credential.
- Every authenticated request checks the backing session for revocation and expiry; logout and password reset invalidate sessions immediately.
- Workspace switching verifies membership, revokes the prior session and issues a new workspace-bound session.
- Email verification and password recovery use hashed, expiring, single-use tokens delivered through SMTP. Production requires verified email.
- Workspace-aware API dependencies validate the requested workspace against the user's membership.
- Viewer is read-only; member can edit CRM; admin can manage team membership; owner has full workspace control.
- CRM queries always constrain by the authorized workspace. Foreign-workspace records are not disclosed.
- Passwords are hashed with Argon2. JWT signing secret is configured via environment and production mode rejects the development default.

The browser stores only the short-lived KRYPTA access token in session storage; the refresh credential is HttpOnly. Login throttling uses database records so limits apply across API workers. HubSpot provider tokens are encrypted at rest with a dedicated Fernet key and refresh before expiry. Production settings enforce strong JWT configuration, HTTPS origins, SMTP delivery and mandatory email verification.

## Boundaries

- **Web client:** presentation and API consumption. It never stores provider secrets.
- **API layer:** validation, authentication, authorization and HTTP contracts.
- **Domain layer:** business rules for leads, sales, customers, support, quotes, campaigns and reporting.
- **Integration adapters:** provider authentication, API clients, normalization and error mapping.
- **Automation layer:** events, scheduling, retries and execution history.
- **Persistence:** PostgreSQL schema, Alembic migrations and workspace-scoped query boundaries.

## API conventions

- Prefix application endpoints with `/api/v1`.
- Use JSON request and response bodies.
- Authenticated endpoints use bearer tokens.
- Workspace-aware endpoints accept `X-Workspace-ID`, which is checked against membership; the token's workspace is the default.
- Validate cross-workspace relationships before writes.
- Record CRM changes in the activity stream without logging credentials or sensitive message bodies.
- Dashboard aggregation must apply the authorized workspace to every source query and must keep monetary totals separated by currency.
- HubSpot OAuth uses the date-versioned token endpoint; provider tokens never leave the API.
- HubSpot sync uses remote-ID mappings and bounded pagination; initial sync is one-way into KRYPTA.

## Security baseline

- Keep OAuth tokens and API keys server-side.
- Load secrets from environment variables or a managed secret store.
- Apply workspace authorization on every data access path.
- Keep access tokens short-lived and bind them to server-side revocable sessions.
- Rotate refresh credentials and store only token hashes.
- Use single-use, expiring password reset and email verification tokens.
- Rate-limit login attempts using shared persistence, not process-local memory.
- Require HTTPS, Secure/HttpOnly refresh cookies and configured email delivery in production.
- Verify inbound webhook signatures where supported.
- Use least-privilege provider scopes.
- Redact credentials and personal data from logs.
- Complete rate limiting, token lifecycle controls, retention, backups and security review before production launch.

## Evolution

Do not split services prematurely. Extract a service only when scale, team ownership, security boundaries or independent release needs justify the added complexity.
