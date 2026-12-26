#!/bin/bash
# Run manually in Unraid User Scripts after downloading a fresh backup.
# This check never replaces the container, updates its settings or restores files.
set -euo pipefail
name=Fontarium
image=ghcr.io/michel-9999/fontarium:1.0.0
trap 'echo "Check failed. Keep the existing container and settings." >&2' ERR

old=$(docker container inspect --format '{{.Image}}' "$name")
echo "Current mounts (keep these paths private and unchanged)"
mounts=$(docker container inspect --format '{{range .Mounts}}{{println .Destination .RW .Source}}{{end}}' "$name")
printf '%s\n' "$mounts"
for pair in '/config true' '/library true' '/inbox false'; do
  if ! grep -Fq -- "$pair " <<< "$mounts"; then
    echo "Expected a mount with this target and write access flag — $pair. Review the current template." >&2
    exit 1
  fi
done

docker exec -i "$name" python - <<'PY'
import sqlite3
import time
from app.core import DB, VERSION
from app.maintenance import archive_path, restore

if VERSION != "1.0.0" or not DB.is_file():
    raise SystemExit("Expected an existing Fontarium 1.0.0 library.")
with sqlite3.connect(DB.as_uri() + "?mode=ro", uri=True) as db:
    if not db.execute("SELECT 1 FROM users LIMIT 1").fetchone():
        raise SystemExit("No existing owner. Check the config mount.")
    if db.execute("SELECT 1 FROM jobs WHERE state IN ('queued','running','waiting_for_review') LIMIT 1").fetchone():
        raise SystemExit("Finish jobs and pending reviews first.")
    row = db.execute("SELECT id, state FROM jobs WHERE kind='backup' ORDER BY id DESC LIMIT 1").fetchone()
if not row or row[1] != "succeeded":
    raise SystemExit("Create a successful backup in Settings > Storage first.")
path = archive_path("backup", row[0])
if not path.is_file() or path.is_symlink() or time.time() - path.stat().st_mtime > 86400:
    raise SystemExit("Create a fresh backup in Settings > Storage and download it today.")
print("Checking", path.name, flush=True)
restore(path, verify=True)
print("Backup verified. Confirm your downloaded copy matches", path.name)
PY

rollback="fontarium:rollback-${old:7:12}"
docker image tag "$old" "$rollback"
echo "Record this local rollback image — $rollback"
docker pull "$image"
if [[ $(docker container inspect --format '{{.Image}}' "$name") != "$old" ]]; then
  echo "The running image changed during verification. Review your settings before continuing." >&2
  exit 1
fi
echo "Check passed. Keep the same mounts and change only Repository to $image."
