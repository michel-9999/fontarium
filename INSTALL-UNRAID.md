# Fontarium on Unraid

Fontarium uses one Linux x86-64 Docker container. The database, curation, font files and archives live on the host. A container replacement keeps them accessible **only when the replacement uses the correct host directories**.

- [Switch an existing local V1 installation](#switch-an-existing-local-v1-installation)
- [Install on a new server](#install-on-a-new-server)
- [Update or roll back](#update-or-roll-back)
- [Verify and restore a backup offline](docs/DEPLOYMENT.md#offline-recovery)

**Before changing a running installation**, check the [GitHub Container Registry package](https://github.com/michel-9999/fontarium/pkgs/container/fontarium). This guide assumes your chosen version has finished building and the package is public. A public source repository alone does not establish that. If the tag is absent or access is denied, keep using the current container.

## Switch an existing local V1 installation

Use this procedure for a container that Unraid manages through its **Docker** tab. If you installed through Compose, use [the Compose instructions](docs/DEPLOYMENT.md#docker-compose) with your existing project. Never start a second server against the same data.

### 1. Record settings and back up

1. Under **Docker → Fontarium → Edit**, switch to **Advanced View** and save a private record of the repository, container name, network, ports, host paths and access modes, user, extra parameters, variables and any extra mounts. Click **Cancel**. Keep the original local image and installation files. Defer image cleanup until migration is verified.
2. In Fontarium, note your family count and a few favorites or collections. Pause automatic sync and inbox scanning under **Settings → Sync**, save and wait for queued work to finish in **Jobs**. Resolve pending import reviews. Avoid library changes during the switch.
3. Run **Settings → Storage → Check integrity**. Investigate errors before continuing. Make sure the appdata pool has room for a backup roughly the size of your originals plus the database.
4. Choose **Create backup** on the same screen. Wait for success, then download the ZIP from **Settings → Jobs** to a private location outside the NAS. Test that copy with your archive tool. Keep your inbox, API key file, custom proxy settings and any generated exports separately. A project export cannot restore the database.
5. For a full manifest and database check, use the short verification step below. If you already have an independent, verified backup, you can skip to step 2.

#### Verify the backup and prefetch the image without a terminal

In **Settings → User Scripts**, add a separate script named `Fontarium migration check`, leave scheduling disabled and select **Edit Script**. The plugin is available under **Apps → User Scripts**. Replace the sample archive name with the exact server-generated filename in Jobs. Adapt the container name if you changed it. Save and use **Run Script** in the foreground.

```bash
#!/bin/bash
set -eu
name=Fontarium
archive=Fontarium-backup-7.zip
image=ghcr.io/michel-9999/fontarium:1.0.0
docker exec "$name" python -m app.cli verify "/config/archives/$archive"
old=$(docker inspect --format '{{.Image}}' "$name")
rollback="fontarium:rollback-${old:7:12}"
docker image tag "$old" "$rollback"
echo "Keep this local rollback tag — $rollback"
docker pull "$image"
echo "Backup verified and image available — $image"
```

This checks the server-side backup, adds an extra local tag to the currently running image and downloads the new image. It leaves the running container in place. Record the printed rollback tag. If any step fails, resolve that error first. The backup verification uses temporary space on both storage locations. Keep the downloaded copy even after verification.

### 2. Change only the repository

1. Go to **Docker → Fontarium → Edit**. Use **Advanced View** if needed. Keep the existing template. Avoid **Add Container** for this migration.
2. Replace the local repository value, usually `fontarium:1.0.0`, with **`ghcr.io/michel-9999/fontarium:1.0.0`**. This pins the first switch to the same application version. No new setup token or database reset is required.
3. Leave **all three mappings unchanged**, including every custom share and subfolder. Check the original host port, user, extra parameters and existing HTTPS or proxy settings. A reverse proxy using the same address and port needs no routing change.
4. Click **Apply → Done**. Expect a short interruption while Unraid replaces the container. Start it if stopped. Review the container logs and confirm **Auto-Start** has the previous setting.

| Container target | Keep your existing host path | Access |
|---|---|---|
| `/config` | The original appdata directory containing `fontarium.sqlite3` | Read/write |
| `/library` | The original font store containing `blobs` | Read/write |
| `/inbox` | The existing drop folder | Read-only |

For example, if the original library lives in `/mnt/user/projects/fonts/library`, keep that full path. The default paths below are for new installations only.

### 3. Confirm your data

Open Fontarium at the same address. Sign in with your existing account if prompted.

**If you see the owner setup page or an empty library, stop the container immediately.** Check the `/config` path against your saved settings. If families appear but files or previews are missing, also verify `/library`. Avoid creating a new owner or initiating another sync during diagnosis.

Compare counts, check a collection, notes and favorites, load a personal font and a Google font if available, then run **Settings → Storage → Check integrity** again. Verify the proxy address if used. Re-enable the previous sync and inbox preferences only after those checks pass. The original ZIP installer and its setup script are no longer part of the update process.

## Install on a new server

1. Start the array and Docker service. Choose a mounted local pool for SQLite under **Main → Pool Devices**. Keep the appdata directory on that pool and exclude it from moves to the array. Prepare three private, separate directories. Grant UID 99 and GID 100 read/write access to the first two and read/traverse access to the inbox. The [directory and template helper](docs/DEPLOYMENT.md#unraid-template-and-directory-preparation) can prepare the default directories through User Scripts.
2. Use **Docker → Add Container**. Select the Fontarium user template if installed, or enter the values below manually. Use **Add another Path, Port, Variable, Label or Device** for missing mappings. Keep the port private on your LAN.
3. Choose **Create** or **Apply**, then **Done**. Enable **Auto-Start** if desired.
4. Obtain the one-time token privately. In **Settings → User Scripts**, create a new unscheduled script containing the two lines below the table. Use **Run Script** in the foreground. Copy the output without sharing or posting it. You can also use the Docker CLI command alone on the host.
5. Open `http://YOUR-NAS:8765` in a trusted browser, substituting your address and port. Paste the token and choose a username and unique password of at least 12 characters. Fontarium removes the token after account creation. Close the output window and remove the temporary script.

| Setting | New installation default |
|---|---|
| Name | `Fontarium` |
| Repository | `ghcr.io/michel-9999/fontarium:latest` |
| Network / privileged | Bridge / off |
| Host port → container | `8765` → `8080` TCP |
| `/config` | `/mnt/cache/appdata/fontarium`, read/write |
| `/library` | `/mnt/user/fonts/library`, read/write |
| `/inbox` | `/mnt/user/fonts/inbox`, read-only |
| WebUI in Advanced View | `http://[IP]:[PORT:8080]/` |
| Extra Parameters | `--user=99:100 --init --cap-drop=ALL --security-opt=no-new-privileges:true --read-only --tmpfs=/tmp:rw,noexec,nosuid,nodev,size=256m --pids-limit=128 --stop-timeout=45` |

```bash
#!/bin/bash
docker exec Fontarium python -m app.cli token
```

The first Google Fonts import can download several gigabytes. As an initial working estimate, allow 10 GB on the appdata pool and 5 GB on the font share, plus backups and personal files. Add the allowances if they share the same physical disk.

Use **Import fonts** for a quick test or **Settings → Sync → Sync now** to start a keyless Google Fonts mirror. The latter enables scheduled sync, initially every 24 hours. Follow progress under **Jobs**. Check **License** for personal preview permissions. Enable watched imports only if you want to scan the inbox.

## Update or roll back

- **Controlled updates** — Keep a numbered tag, review the release notes and verify a new backup before changing the tag in **Edit → Repository**.
- **Follow stable releases** — After verifying the first switch, change the repository to `ghcr.io/michel-9999/fontarium:latest` when ready to run the current stable release. This may install a newer version immediately. Afterward use **Docker → Check for Updates** and select the available Fontarium update. Back up before applying it. Publishing a new image does not by itself replace your running container.
- **Failed first switch** — For this same-version migration, return to **Edit → Repository** and enter the saved local rollback tag, or the previous local image name if still available. Keep all original mappings and settings. Apply, start, sign in and check integrity. Avoid **Force Update** for a local-only image.
- **Later version or schema changes** — An older image may be unable to read a newer database. Stop the container, preserve the current directories and [restore the verified pre-update archive into two fresh locations](docs/DEPLOYMENT.md#offline-recovery) with the matching older version. Reconnect those restored paths only after validation.

See [deployment details](docs/DEPLOYMENT.md) for reverse proxy settings, permissions, CLI checks and recovery.
