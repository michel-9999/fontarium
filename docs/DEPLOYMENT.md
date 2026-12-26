# Deployment reference

Use the [Unraid installation and migration guide](../INSTALL-UNRAID.md) for the Docker GUI. Use one container manager and one server process per library. The production image targets Linux on x86-64. The registry examples require the [Fontarium GHCR package](https://github.com/michel-9999/fontarium/pkgs/container/fontarium) and the desired tag to have been published and made public. If a pull fails, keep the current service running and check package visibility and network access.

## Unraid template and directory preparation

**New installations only.** An existing Unraid container should keep its saved template and paths. For new installs, you can configure the fields manually as described in the [Unraid guide](../INSTALL-UNRAID.md#install-on-a-new-server) or use [my-Fontarium.xml](../docker/unraid/my-Fontarium.xml).

For the helper below, create a private user share called `fonts` and ensure the `cache` pool is mounted. Download the raw XML from this repository's trusted release into `/mnt/user/fonts/my-Fontarium.xml`. Review it before installation. It will be copied into the Docker Manager user template directory on the Unraid boot drive. Change the paths in both the template and the helper for a different pool or share.

In **Settings → User Scripts**, add an unscheduled script, paste the following contents, save and run it in the foreground. This script uses administrator privileges, checks the registry pull, sets permissions only on directories it creates and verifies the image can use these mounts. Keep an existing template if present.

```bash
#!/bin/bash
set -eu
image=ghcr.io/michel-9999/fontarium:latest
config=/mnt/cache/appdata/fontarium
root=/mnt/user/fonts
dest=/boot/config/plugins/dockerMan/templates-user
mountpoint -q /mnt/cache
mountpoint -q /boot
test -d "$root"
test -f "$root/my-Fontarium.xml"
test ! -L "$root/my-Fontarium.xml"
test ! -e "$dest/my-Fontarium.xml"
test ! -e "$config/fontarium.sqlite3"
docker pull "$image"
for dir in /mnt/cache/appdata "$config" "$root/library" "$root/inbox"; do
  test ! -L "$dir"
  if [ ! -e "$dir" ]; then
    mkdir "$dir"
    chown 99:100 "$dir"
    chmod 0770 "$dir"
  fi
  test -d "$dir"
done
docker run --rm --network none --user 99:100 --read-only \
  --cap-drop=ALL --security-opt=no-new-privileges:true \
  --tmpfs /tmp:rw,noexec,nosuid,nodev,size=256m \
  -v "$config:/config" -v "$root/library:/library" -v "$root/inbox:/inbox:ro" \
  "$image" python -m app.preflight
mkdir -p "$dest"
cp -n "$root/my-Fontarium.xml" "$dest/"
echo "Template ready. Go to Docker > Add Container."
```

Refresh the Docker tab. Under **Add Container → Template**, choose Fontarium in the user templates. Check the directory paths before creating the container. A different UID and GID require matching changes in Extra Parameters, the directory creation commands and the preflight command.

## Docker Compose

Install Docker with Compose v2. Create three separate private directories on the host. The database directory must be on a local filesystem with SQLite WAL support. The selected UID and GID need read/write access to the config and library directories and read/traverse access to the inbox.

For production, copy [compose.yaml](../compose.yaml) and [.env.example](../.env.example) to a private project directory. Copy `.env.example` to `.env` only if it does not exist. Edit `.env` to match your absolute paths, UID, GID and port. The production file uses the latest stable image. Change the `image` field to a specific published tag to pin a version.

```bash
docker compose config --quiet
docker compose pull fontarium
docker compose run --rm --no-deps fontarium python -m app.preflight
docker compose up -d --no-build fontarium
docker compose ps
```

For the initial installation, retrieve the one-time token privately using `docker compose exec fontarium python -m app.cli token` and follow the [first-run guide](../INSTALL-UNRAID.md#install-on-a-new-server).

**Existing Compose installations:** take a verified backup and record the current image, project name, custom arguments, environment and volumes. Keep the existing project directory and settings. Replace only the old local image reference in your own Compose file with `ghcr.io/michel-9999/fontarium:1.0.0` for a same-version migration. Remove the service's previous `build` directive. Run the production commands above. The preflight process checks access and exits without starting another server. Check your account and data before changing to a newer version or the `latest` tag.

To evaluate the source locally from a checkout, use `docker compose -p fontarium-dev -f compose.dev.yaml up -d --build`. This builds `fontarium:dev`, creates a container named `FontariumDev` and uses named volumes and a loopback-only port. Choose a free port if production already uses port 8765. Use `docker exec FontariumDev python -m app.cli token` for its separate initial account. Keep development isolated from all production mounts and never remove volumes containing needed data.

## Configuration

`CONFIG_PATH`, `LIBRARY_PATH` and `INBOX_PATH` set host paths in the production Compose file. `FONTARIUM_UID`, `FONTARIUM_GID` and `FONTARIUM_PORT` are Compose inputs for Docker, defaulting to 99, 100 and 8765. The following settings apply inside the container.

| Container setting | Default | Meaning |
|---|---|---|
| `TZ` | `Europe/Brussels` | Container time zone. Database timestamps are UTC. |
| `FONTARIUM_CONFIG_DIR` | `/config` | Internal path for SQLite, jobs and cache. Keep this unchanged when editing host paths. |
| `FONTARIUM_LIBRARY_DIR` | `/library` | Internal original store |
| `FONTARIUM_INBOX_DIR` | `/inbox` | Internal inbox, mounted read-only |
| `FONTARIUM_SYNC_HOURS` | `24` | Initial sync interval, 1–8,760 hours. Once initialized, adjust it in **Settings → Sync**. |
| `FONTARIUM_PARSER_WORKERS` | `2` | Concurrent subprocess ceiling, 1–8. The scheduler processes one queued job at a time. |
| `FONTARIUM_MAX_UPLOAD_MB` | `512` | Batch and individual ZIP size limit in MiB, 1–8,192 |
| `FONTARIUM_MAX_FONT_MB` | `100` | Individual font size in MiB, 1–512 |
| `FONTARIUM_MAX_EXPANDED_MB` | `2048` | Expanded ZIP limit in MiB, 1–32,768 |
| `FONTARIUM_MAX_ENTRIES` | `5000` | ZIP entry limit, 1–20,000 |
| `FONTARIUM_MAX_RATIO` | `100` | Per-entry expansion ratio ceiling, 1–10,000 |
| `FONTARIUM_SECURE_COOKIES` | `false` | Set to `true` when clients always use HTTPS. |
| `FONTARIUM_ALLOWED_HOSTS` | empty | Comma-separated hostnames or IPv4 addresses with no scheme or port. Health checks also accept localhost. |
| `GOOGLE_FONTS_API_KEY_FILE` | unset | Optional readable secret file for popularity and trending rankings |

In Compose, add any extra options to the service's `environment` mapping. In Unraid, use **Edit → Add another Path, Port, Variable, Label or Device → Variable**. Unknown `FONTARIUM_` names passed directly to the app cause startup to fail. Raising archive or file limits requires adequate memory, staging space and request-size allowances on any proxy.

### Optional API key

Core sync uses GitHub and needs no API key. For ranking data, store a Google Fonts Developer API key as a single line in a protected file readable by the selected UID or group. Bind-mount it read-only at `/run/fontarium-key` and set `GOOGLE_FONTS_API_KEY_FILE=/run/fontarium-key` inside the container. Keep the source file outside the build directory, source control, inbox and backups. Retain the same mount during migration.

### HTTPS and networking

Keep direct HTTP access private. Use a private VPN or a trusted HTTPS proxy for remote access. Give Fontarium a dedicated hostname, proxy the origin root to internal port 8080 or the selected host port, and pass the original `Host` header including any nonstandard port. Preserve the browser's `Origin` header. Restrict direct HTTP access at the network level. Allow for multipart overhead on uploads. For example, `client_max_body_size 520M;` accommodates the default request limit in Nginx. The UI polls job status over HTTP without WebSockets.

For HTTPS-only use, set `FONTARIUM_SECURE_COOKIES=true` and `FONTARIUM_ALLOWED_HOSTS=fonts.example.net` with your hostname. The backend ignores forwarded IP headers and rate limits a reverse proxy as one client. An image-only update can keep existing proxy and cookie settings unchanged.

## Administration

| Command | Purpose |
|---|---|
| `docker exec Fontarium python -m app.cli token` | Initial setup only |
| `docker exec -it Fontarium python -m app.cli reset-password` | Replace the owner's password and invalidate sessions |
| `docker exec Fontarium python -m app.cli check` | Verify database and original files. Use when other jobs are idle. |
| `docker exec Fontarium python -m app.cli backup /config/archives/manual-01.zip` | Create a private backup using a new filename. The Jobs page lists UI-created archives. |
| `docker exec Fontarium python -m app.cli verify /config/archives/manual-01.zip` | Validate a local backup without installing it |
| `docker logs --tail 80 Fontarium` | Startup and service diagnostics |

Use **Settings → Storage** for routine backups. The CLI requires an unused target filename. Do not copy the running SQLite file by itself. A full backup is sensitive and unencrypted. Keep a verified copy outside the NAS. Back up the inbox, external secrets, custom proxy settings and generated archives separately.

`/healthz` reports process liveness. `/readyz` checks database access, application directories and the built client. Docker's health check targets the internal readiness endpoint. Readiness is independent of Google Fonts or other providers.

## Offline recovery

This is a disaster recovery procedure. An ordinary image update uses the existing directories. If storage is missing, check mount paths first. Restore only trusted archives and use the version that created the backup.

1. Choose two unused directories on the correct pool and share. Keep both original directories intact. Account for enough free space to restore all files. The example uses a backup named `Fontarium-backup-7.zip` in `/mnt/user/backups`. Make sure the file is readable by UID 99 or GID 100.
2. Confirm you have the matching image. For version 1.0.0, use the published `ghcr.io/michel-9999/fontarium:1.0.0` image, the original locally built `fontarium:1.0.0` or the saved local rollback tag. Set `image` accordingly. Adjust the script's paths and user if necessary. The example runs from a host Bash shell or an unscheduled Unraid User Script. On a replacement host with no existing container, omit `docker stop Fontarium`.
3. Run the block. The verification reads the backup and checks its contents using temporary storage. The next step stops the running server and restores into the new directories. It never writes to the original directories. If verification fails or the restore is interrupted, investigate the error before selecting two new unused directories for a retry.

```bash
#!/bin/bash
set -eu
image=ghcr.io/michel-9999/fontarium:1.0.0
config=/mnt/cache/appdata/fontarium-restored
library=/mnt/user/fonts/library-restored
backups=/mnt/user/backups
file=Fontarium-backup-7.zip
mountpoint -q /mnt/cache
test -f "$backups/$file"
test ! -e "$config"
test ! -e "$library"
docker image inspect "$image" >/dev/null || docker pull "$image"
mkdir "$config" "$library"
chown 99:100 "$config" "$library"
chmod 0770 "$config" "$library"
mounts=(--rm --network none --user 99:100 -v "$config:/config" -v "$library:/library" -v "$backups:/restore:ro")
docker run "${mounts[@]}" "$image" python -m app.cli verify "/restore/$file"
docker stop Fontarium
docker run "${mounts[@]}" "$image" python -m app.cli restore "/restore/$file"
docker run "${mounts[@]}" "$image" python -m app.cli check
```

4. After the restore and integrity check both succeed, edit the existing stopped container. Select the matching image, map `/config` to the new config path and `/library` to the new library path together. Retain the inbox mapping as read-only. In Compose, make the equivalent changes to the service and its `.env` file. Never start multiple writers on the same pair of directories.
5. Sign in with the account from the backup. Confirm previews, notes, counts, collections and permissions. Rerun **Check integrity**. Keep the original data and record the new paths. If a failed restore left the original container stopped and its existing data is safe to use, leave its old mappings and matching version intact and restart it.

See [Unraid Docker settings](https://docs.unraid.net/unraid-os/using-unraid-to/run-docker-containers/managing-and-customizing-containers/), [GitHub Container Registry](https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-container-registry) and [SQLite online backup](https://www.sqlite.org/backup.html).
