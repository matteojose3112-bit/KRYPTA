# KRYPTA Authorization & Tenant-Isolation Review

**Status:** Internal code-path review completed for the current API routes. This is not an independent penetration test or a production security certification.

## Workspace context

- Every authenticated request validates the JWT signature, user, persistent session, expiry and revocation state.
- Access tokens are bound to one workspace. If X-Workspace-ID is supplied, it must match the workspace embedded in the token.
- Changing workspaces must use POST /api/v1/auth/select-workspace. That flow verifies membership, revokes the prior session and issues a new workspace-bound token.
- Resource reads and writes are scoped to the authenticated membership workspace. Cross-workspace references are rejected before writes; foreign resource IDs are returned as not found where appropriate.

## Role policy

| Capability | Allowed roles |
| --- | --- |
| Read workspace CRM, pipeline, customer, campaign, quote, ticket and analytics data | Any active workspace member |
| Create and edit leads, deals, companies, contacts, tickets, quotes, campaigns, templates and automation rules | Owner, admin, member |
| Merge leads, companies and contacts | Owner, admin |
| Manage workspace membership and roles | Owner, admin, with owner/admin promotion restrictions |
| Inspect queue and retry dead-letter jobs | Owner, admin |
| Connect, disconnect and synchronize HubSpot/Gmail | Owner, admin |
| Send manual Gmail messages | Owner, admin, member |

## Abuse controls

| Action | Limit |
| --- | --- |
| Failed login | 5 per 15 minutes per IP/account and IP bucket |
| Registration | 20 per hour per IP |
| Password recovery and verification resend | 3 per hour per IP/account and IP bucket |
| HubSpot sync and retry | 6 per hour per workspace/user/IP |
| Manual Gmail send | 30 per hour per workspace/user |

The shared limiter persists HMAC-derived identity buckets, not raw IP/account identifiers, and returns Retry-After on rejection. OAuth callbacks validate signed state and re-check the user's active account and owner/admin membership before storing tokens.

## Reviewed route families

- Authentication and workspace selection/session lifecycle.
- Workspace membership and role administration.
- Leads, deals and pipeline stages.
- Companies, contacts, duplicate review and merge operations.
- Support tickets and internal comments.
- Quotes and quote decisions.
- Campaigns and performance attribution.
- Automations, execution history and dead-letter queue controls.
- HubSpot and Gmail connection, send, sync and history routes.
- Dashboard, analytics, activity and customer timeline.

## Regression evidence

- Existing API tests cover role restrictions, workspace isolation, foreign references, integration mapping isolation and lifecycle behavior.
- Added a regression test proving a valid membership in another workspace cannot be selected merely by changing X-Workspace-ID; the caller must first use the workspace-switch flow.
- CI remains the authoritative verification record for the current commit. Do not treat this document as proof that a separate external audit has occurred.

## Remaining security gates

- Obtain an independent security review before handling real customer production data.
- Validate production cookie/origin behavior behind the selected hosting proxy and domain configuration.
- Configure secret storage, rotation, incident access and retention policies.
- Keep HubSpot outbound writes disabled until the documented field ownership and conflict policy is implemented and reviewed.
