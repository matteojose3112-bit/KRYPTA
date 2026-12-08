# Changelog

All notable changes to KRYPTA are documented here. The format follows Keep a Changelog.

## [Unreleased]

### Added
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
- API version updated to 0.3.0.
- Dashboard now bootstraps an authenticated workspace and supports workspace switching.
- README, architecture and roadmap updated for the first secure CRM/revenue workflow.

### Security notes
- Bearer tokens are held in browser session storage and expire after the configured access-token lifetime.
- Token revocation/refresh, email verification, password reset and login rate limiting are not implemented yet.
- Team members must already have a KRYPTA account before being added to a workspace.
- External provider integrations remain planned.
