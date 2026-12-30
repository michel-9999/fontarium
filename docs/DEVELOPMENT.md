# Develop and release Fontarium

Start with a topic branch from `main`. Keep production credentials and all real libraries outside the checkout. For a container-only development setup, use the [isolated Compose project](../README.md#build-from-source).

## Native development

Use x86-64 Linux, Python 3.12, Git, libseccomp2, SQLite with WAL, JSON and FTS5, and Node.js 24 with npm. WSL2 works with a checkout on the Linux filesystem. The parser needs Linux seccomp. Use a regular user and run the commands below from the repository root in Bash.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --only-binary=:all: --require-hashes -r requirements-dev.txt
python -m pip check
(cd frontend && npm ci && npm run build)

mkdir -p runtime/{config,library,inbox}
export FONTARIUM_CONFIG_DIR="$PWD/runtime/config"
export FONTARIUM_LIBRARY_DIR="$PWD/runtime/library"
export FONTARIUM_INBOX_DIR="$PWD/runtime/inbox"
python -m app.preflight
python -m uvicorn app.main:app --workers 1 --no-proxy-headers --host 127.0.0.1 --port 8080
```

Read `runtime/config/setup-token` privately in a second shell, open `http://127.0.0.1:8080` and create a disposable owner. The `runtime` directory persists between starts and is ignored by Git. For client hot reload, leave the server running and use `cd frontend && npm run dev -- --host 127.0.0.1` in the second shell. Open the Vite URL it prints. Vite proxies requests to the local API. The production image builds its own copy of the client.

## Checks

From the repository root, activate the virtual environment and run the relevant checks. CI runs both application and container tests.

```bash
ruff check app tests migrations
mypy app
(cd frontend && npm ci && npm run lint && npm test && npm run build)
python -m pytest -q
(cd tests/e2e && npm ci && npx playwright install --with-deps chromium && npm test)
docker compose config --quiet
docker compose -f compose.dev.yaml config --quiet
docker build --pull --platform linux/amd64 -t fontarium:ci .
IMAGE=fontarium:ci bash tests/container-smoke.sh
```

The [browser test](../tests/e2e/README.md) runs its own server. The [Docker test](../tests/container-smoke.sh) uses temporary volumes with no published port. It creates an owner, imports a real font and recreates the container to check that login, favorite state and original bytes survive. Use `python -B tests/benchmark.py` for a local benchmark.

The optional `python tests/live_google.py --allow-network` check contacts Google Fonts upstream twice using a temporary library and a small set of families. Upstream changes can affect this check. CI omits it.

For dependency updates, regenerate all direct and transitive Python pins and wheel hashes in a fresh Linux Python 3.12 environment. Check the runtime and development requirements independently. For client changes commit the corresponding npm lockfile. Review third-party notices whenever dependencies or assets change.

## Publishing images

[GitHub Actions](../.github/workflows/docker.yml) builds a Linux amd64 image only after verification. It publishes the same tested image using GitHub's short-lived workflow token. No personal token or Docker Hub account is needed.

| Event | Registry result |
|---|---|
| Pull request or push to `main` | Test and build only |
| Push to `develop` | Update `ghcr.io/michel-9999/fontarium:develop` |
| Publish a regular GitHub release tagged `vX.Y.Z` | Publish `:X.Y.Z` and update `:latest` |
| Create a branch named `release/X.Y.Z` | Publish the stable images, then create the matching GitHub release from the changelog |
| Run the workflow manually on `main` | Test only unless the publish box is selected |

Use **one** stable publishing method per version. Reserve release branches for maintainers. Create them at a reviewed commit with a matching `## X.Y.Z` heading in `CHANGELOG.md`. The release job uses the workflow token after the container upload, so the resulting GitHub release does not trigger a second build. Avoid reusing a published version or releasing an older version over `latest`. The [publish script](../.github/scripts/publish.sh) checks version consistency. A mismatched release tag or branch fails before upload.

### Make a release

1. Update `VERSION` in `app/core.py` and the version label in `Dockerfile`. In `frontend` run `npm version X.Y.Z --no-git-tag-version` with the new number. Commit both npm files. Update the [changelog](../CHANGELOG.md) and any version-specific installation steps.
2. Run the tests on a pull request. For schema changes include a forward migration and rehearse upgrade, backup and recovery on disposable copies. Check existing presets, collections and previews. Review and merge.
3. On GitHub choose **Releases → Draft a new release**. Create a tag such as `v1.0.1` at the reviewed commit. Describe changes and backup requirements and publish a regular release. Prereleases do not advance `latest`.
4. Check **Actions → Test and publish Fontarium**. Confirm that the publish step actually ran and succeeded. Verify the version and `latest` on the [package page](https://github.com/michel-9999/fontarium/pkgs/container/fontarium). Confirm an unauthenticated pull from a clean client before announcing availability.

### First publication

GitHub controls the package visibility separately. For public pulls, the package owner can open **Packages → fontarium → Package settings → Danger Zone → Change visibility** and choose **Public**. Review the confirmation carefully. The image then becomes available to everyone. See [GitHub package visibility](https://docs.github.com/en/packages/learn-github-packages/configuring-a-packages-access-control-and-visibility).

Unraid updates remain under the server owner's control. Follow the [migration and rollback guide](../INSTALL-UNRAID.md) before changing a running installation.
