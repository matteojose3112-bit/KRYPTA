# HubSpot Sync — Operational Contract

KRYPTA currently supports **one-way HubSpot → KRYPTA imports only**. No contact or deal updates are sent back to HubSpot. This remains intentional until outbound scopes, ownership rules, and conflict handling receive a separate review.

## Imported records and fields

| HubSpot object | KRYPTA record | Imported fields |
| --- | --- | --- |
| Contact | Lead | First name, last name, email, company |
| Deal | Deal | Title, amount, currency, mapped pipeline stage, expected close date |

Contacts are matched by an existing workspace-scoped remote object mapping first, then by exact normalized email. Deals are matched by their workspace-scoped remote object mapping. Imports do not use fuzzy identity matching.

## Field ownership rules

Each remote object mapping stores a JSON snapshot of the fields last imported from HubSpot.

- **New local record:** imported values are applied and recorded as HubSpot-owned snapshots.
- **Existing local record without a snapshot:** empty fields may be filled from HubSpot; populated fields remain KRYPTA-owned.
- **HubSpot-owned field:** a later import may update it only when the current KRYPTA value still equals the previous imported snapshot.
- **Local edit:** if a value differs from its previous snapshot, KRYPTA records local ownership for that field. This includes intentionally clearing a value. Future imports do not overwrite locally owned fields.
- **Legacy mapping:** fields with no historical snapshot are handled conservatively: blanks may be populated, while populated values become locally owned.

The ownership marker is stored with the mapping, so the decision survives worker restarts and later sync runs. The sync does not attempt to infer intent from timestamps or fuzzy comparisons.

## Reliability and recovery

- Sync requests enqueue a durable `hubspot.sync` job and return a queued sync-run record.
- A database constraint permits only one queued/running/retrying HubSpot run per workspace.
- Contact and deal progress, imported counts, and pagination cursors are persisted. Contact completion is committed before deal import begins. Both contact and deal object-map lookups are additionally constrained by the active workspace, so even a corrupted cross-tenant mapping cannot redirect an import into another workspace.
- The queue applies bounded retries/backoff and moves exhausted jobs to a terminal failed/dead-letter state.
- Workspace owners and admins can retry failed runs while the HubSpot connection is active.
- Sync history and progress are workspace-scoped. The Integrations screen refreshes active runs and exposes per-object progress and retry controls.

## Explicitly out of scope

- No outbound contact/deal create, update, or delete calls.
- No bidirectional conflict resolution or automatic source-of-truth switching.
- No webhook-driven sync or multi-touch merge behavior.
- No automatic enabling of additional HubSpot OAuth scopes.

Before any outbound capability is considered, it requires an explicit allowlist of writable fields and objects, per-field source-of-truth rules, loop prevention, idempotency keys, audit history, permission checks, and tests for simultaneous edits and partial failures.
