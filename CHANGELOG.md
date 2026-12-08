# Changelog

All notable changes to KRYPTA are documented here. The format follows Keep a Changelog.

## [Unreleased]

### Added
- SQLAlchemy 2 persistence foundation with PostgreSQL and SQLite support.
- Alembic migration configuration and initial leads-table migration.
- Lead model with UUID identifiers, contact details, source, status, notes and timestamps.
- Validated lead create, read and update schemas.
- Lead API endpoints for listing, searching, filtering, creating, retrieving, updating and deleting.
- React Leads workspace connected to the API, including create form, search, status filter, inline status updates and delete flow.
- API tests covering lead creation, normalization, filtering, updates, deletion, not-found behavior and invalid input.
- Documentation for local database setup, migrations, API endpoints and current security limitations.

### Changed
- Updated API version to 0.2.0.
- Updated roadmap to reflect the completed first CRM vertical slice.
- Dashboard navigation now opens a functional Leads workspace instead of a placeholder view.

### Notes
- Authentication and workspace isolation are still pending. Do not expose the early API to untrusted users or store sensitive production data.
- HubSpot, Gmail, Zapier and Google Sheets integrations remain planned.