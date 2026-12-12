# KRYPTA Operations Runbook

This runbook supports the first staging deployment and routine recovery. KRYPTA is not production-ready until these steps have been exercised against a real staging environment.

## Service health

- API liveness: GET /api/v1/health confirms the API process responds.
- API readiness: GET /api/v1/ready confirms the API can execute a database query and returns HTTP 503 when the database is unavailable.
- Worker health: GET /api/v1/health/worker reports workers with a fresh heartbeat; it returns HTTP 503 if no worker has checked in during the last 60 seconds.
- API request logs are structured JSON and include a validated request ID. HMAC-derived rate-limit attempt records are pruned after two days; worker heartbeat records older than 30 days are pruned as new workers check in. Use the response X-Request-ID to correlate a client report with API logs. Request logs intentionally omit query strings, headers and bodies.
- Worker logs include lifecycle and iteration failures. A stale heartbeat indicates a stopped, crashed, or database-disconnected worker; inspect process and database logs before restarting it.

## Monitoring and alert thresholds

Connect platform metrics and structured logs to the hosting provider's alerting system. These are starter thresholds to tune against real staging traffic, not alerts already provisioned by this repository:

- Page the operator when API readiness remains HTTP 503 for more than one minute.
- Alert when worker health returns HTTP 503 or the active worker count remains zero for more than one minute.
- Alert when the workspace queue reports any dead-letter jobs, or when the oldest pending job is older than ten minutes during normal operating hours.
- Alert on sustained API 5xx responses above 2% over five minutes and investigate elevated p95 response latency.
- Alert when database connection usage or storage approaches 80% of the provisioned limit.
- Correlate API errors with X-Request-ID and inspect worker iteration failures before retrying jobs.

The owner/admin endpoint GET /api/v1/automations/metrics exposes workspace queue depth, oldest pending timestamp and active worker count. The public worker health endpoint is suitable for a hosting-platform health probe. Avoid exposing the authenticated queue metrics endpoint as a public health check.

## PostgreSQL backup

Use a dedicated database role with backup permissions and a protected destination. Never put database passwords in shell history or commit backup files.

```bash
pg_dump --format=custom --no-owner --no-acl --file="krypta-$(date -u +%Y%m%dT%H%M%SZ).dump" "$DATABASE_URL"
```

- Encrypt the backup at rest and transfer it to storage separate from the database host.
- Restrict access to operators who need restore capability.
- Set retention according to the operator's legal and business requirements; this repository does not prescribe a retention period.
- Back up the Fernet keys for connected Gmail and HubSpot credentials separately in a managed secret store. A database backup without matching encryption keys cannot restore usable provider connections.

## Restore drill

Perform this only against a separate recovery database, never over the live database during a drill.

```bash
createdb krypta_restore
pg_restore --clean --if-exists --no-owner --no-acl --dbname=krypta_restore "krypta-backup.dump"
```

Then point a temporary API instance at the restored database and verify:

1. alembic current reports the expected schema revision.
2. GET /api/v1/ready returns HTTP 200.
3. A test account can authenticate and workspace-scoped CRM records can be read.
4. Background jobs and integration sync records are present. Do not blindly replay jobs until provider-side effects are understood.
5. The required Gmail and HubSpot encryption keys decrypt a test connection, if those integrations are in use.

Record backup timestamp, restore duration, data-loss window and failed checks. Repeat on an operator-defined schedule.

## Worker recovery

1. Check GET /api/v1/health/worker and worker process logs.
2. If no fresh heartbeat exists, inspect the worker exit reason and database connectivity.
3. Restart one worker process using the deployment platform's process manager.
4. Confirm a fresh heartbeat appears and queued jobs progress.
5. Inspect dead-letter jobs through the owner/admin queue interface. Retry only after the underlying cause is fixed.
6. The queue reclaims jobs whose lease is older than five minutes. Inspect existing jobs and idempotency keys before manually re-enqueuing work.

## Deployment and rollback checklist

- Set APP_ENV=production, a unique JWT secret of at least 32 characters, HTTPS CORS origins and HTTPS WEB_APP_URL.
- Set REQUIRE_EMAIL_VERIFICATION=true; configure SMTP host, sender, TLS and credentials.
- Configure PostgreSQL and run alembic upgrade head as a release step before switching API traffic.
- Configure Gmail/HubSpot OAuth credentials and their dedicated Fernet encryption keys only when those integrations are enabled. Store secrets in the platform secret manager.
- Deploy the API and web client; run a separate worker process against the same database.
- Verify API liveness/readiness, worker heartbeat, signup/email verification, login/session revocation, workspace isolation, CRM lifecycle and integration failure/retry behavior.
- Keep the previous application release available. Redeploy the previous release only after checking migration compatibility; do not automatically downgrade a production database.
- Record operator, deployment SHA, migration revision, smoke-test result and rollback decision for every release.

## Known launch gates

- A staging deployment and end-to-end smoke-test run have not yet been completed from this repository.
- Configure a real SMTP provider and validate deliverability and recovery messages.
- Exercise backup encryption, off-host retention and a full restore drill.
- Complete the independent security review and browser end-to-end suite before production launch.
- HubSpot sync remains import-only; outbound writes are intentionally disabled.
