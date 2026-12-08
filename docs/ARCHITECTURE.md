# Architecture

## Direction

KRYPTA starts as a **modular monolith** with a separately deployable React client and FastAPI application. This keeps operations straightforward while preserving domain boundaries.

```text
Browser -> React + Vite (apps/web)
             | HTTPS / JSON
             v
          FastAPI (apps/api)
             |
             +-- Domain modules
             +-- Integration adapters
             +-- Automation services
             |
             v
          PostgreSQL (planned)
             +-- Gmail API (planned)
             +-- HubSpot API (planned)
             +-- Zapier webhooks (planned)
             +-- Google Sheets API (planned)
```

## Boundaries
- **Web client:** presentation and API consumption. It never stores provider secrets.
- **API layer:** validation, authentication, authorization and HTTP contracts.
- **Domain layer:** business rules for leads, sales, customers, support, quotes, campaigns and reporting.
- **Integration adapters:** provider authentication, API clients, normalization and error mapping.
- **Automation layer:** events, scheduling, retries and execution history.
- **Persistence:** PostgreSQL schema, migrations and query boundaries.

## API conventions
- Prefix application endpoints with `/api/v1`.
- Use JSON request and response bodies.
- Validate input at the boundary and return actionable errors.
- Make state-changing integration operations idempotent where possible.
- Record integration outcomes without logging secrets or sensitive message bodies.

## Security baseline
- Keep OAuth tokens and API keys server-side.
- Load secrets from environment variables or a managed secret store.
- Apply workspace authorization on every data access path.
- Verify inbound webhook signatures where supported.
- Use least-privilege provider scopes.
- Redact credentials and personal data from logs.
- Add rate limiting, retention controls and audit events before production.

## Evolution

Do not split services prematurely. Extract a service only when scale, team ownership, security boundaries or independent release needs justify the added complexity.
