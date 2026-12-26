# Changelog

## Unreleased

- Added an AI development disclaimer to the README and adopted the MIT License for Fontarium. Future Docker images include the license at `/app/LICENSE`.

## 1.0.0

### Library

- Added keyless Google Fonts sync, personal uploads, a watched inbox, family and release history, local previews, glyph inspection, smart collections and bulk organization.
- Added a typography workbench, comparison, font pairing, saved presets, PNG and SVG output, and permission-aware project exports.
- Added owner authentication, isolated font processing, integrity checks, snapshot backups and offline recovery.

### Distribution

- Migrated the local Unraid package to a Docker build from source with hash-checked Python wheels and npm lockfiles.
- Added automated browser, API and Docker recreation checks and release publication through GitHub Actions.
- Kept the local V1 database schema at `0002`, the existing owner credentials, storage paths inside the container and the application version. No database conversion is needed when migrating an existing V1 installation.
- Renamed the bundled workbench example to Alpine. Existing saved presets preserve their text and background selection.
