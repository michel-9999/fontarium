# Working on Fontarium

Read the feature request and relevant code before editing. The repository root contains both the FastAPI backend and Vue client. Consult [architecture](docs/ARCHITECTURE.md), [development](docs/DEVELOPMENT.md) and [Unraid deployment](INSTALL-UNRAID.md) for cross-cutting changes.

## Protect existing libraries

- Never operate on a real library for tests. Use fresh temporary config, library and inbox directories, or the isolated development Compose project. Keep the inbox read-only.
- Maintain one server worker, SQLite WAL, the coordinator lock and short transactions. Add forward Alembic migrations for schema changes. Test an upgrade from the preceding schema and run a recovery test against fresh storage.
- Preserve original bytes, previous releases, notices, review records, annotations and memberships. Keep account data and curation separate from upstream updates. Never automatically discard originals or recreate a database on failure.
- Keep owner-only authentication, setup-token checks, origin and CSRF controls, parser isolation and input limits in effect. Respect per-release permissions in the backend and client, including collection faces and exports.
- Preserve the deployment contract unless an explicit change includes migration instructions. The service runs as UID 99, GID 100, on port 8080 with `/config` and `/library` writable and `/inbox` read-only. Keep existing reverse proxies and persistent mounts working.

## Make changes reviewable

- Use Python 3.12 type annotations and strict TypeScript. Keep the Vue components responsive and preserve the dark and light themes, pink accents and real local font rendering. Avoid production fixtures and external rendering dependencies.
- For API changes, update the server, `frontend/src/types.ts`, the consuming components and `CONTRACT.md` together. Keep stored presets backward compatible.
- Use the locked dependencies. Commit source and migration files. Exclude generated bundles, dependencies, personal data and secrets. Keep bundled third-party notices intact.
- Use feature branches and focused pull requests. Reserve `release/*`, publishing workflows and package permissions for explicit release work. Avoid logging tokens or private configuration in CI.
- Run the relevant checks in [Development](docs/DEVELOPMENT.md) and add a regression test for behavior changes. For changes to startup, packaging, database or mounts, exercise container recreation with persistent test volumes.
- Summarize the changes, tests performed and limitations. Update user-facing instructions and the changelog for changes that affect users.
