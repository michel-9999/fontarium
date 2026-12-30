#!/usr/bin/env bash
# No published ports or host data. Only remove the resources this test created.
set -euo pipefail

image="${IMAGE:-fontarium:1.1.0}"
name="fontarium-test-$$-${RANDOM}"
scratch=$(mktemp -d)
container=
volumes=()
cleanup() {
  if [[ -n "$container" ]]; then docker rm -f "$container" >/dev/null || true; fi
  for volume in "${volumes[@]}"; do docker volume rm "$volume" >/dev/null || true; done
  rm -rf "$scratch"
}
trap cleanup EXIT
for v in config library inbox; do volumes+=("$(docker volume create)"); done

start() {
  container=$(docker run -d --name "$name" --pull=never --network none --user 99:100 --init --read-only \
    --tmpfs /tmp:rw,noexec,nosuid,nodev,size=256m --cap-drop=ALL --security-opt=no-new-privileges:true \
    -v "${volumes[0]}:/config" -v "${volumes[1]}:/library" -v "${volumes[2]}:/inbox:ro" "$image")
  for _ in {1..50}; do
    if docker exec "$container" python -c "from urllib.request import urlopen; urlopen('http://127.0.0.1:8080/readyz', timeout=3).close()" >/dev/null 2>&1; then return; fi
    sleep 1
  done
  docker logs "$container"
  exit 1
}

cat > "$scratch/verify.py" <<'PY'
import os
import secrets
import sys
import time
from pathlib import Path

import httpx

assert os.geteuid() == 99 and os.getegid() == 100
base = "http://127.0.0.1:8080"
with httpx.Client(base_url=base+"/api/v1/", headers={"X-Fontarium":"1"}, trust_env=False) as c:
    assert "<title>Fontarium</title>" in c.get(base + "/").raise_for_status().text
    assert c.get("library").status_code == 401
    cred = dict(username="CI", password="smoke-only-password")
    path = Path("/app/frontend/dist/fonts/Inter.woff2")
    token_path = Path("/config/setup-token")
    if sys.argv[1] == "begin":
        assert not c.get("setup/status").json()["initialized"]
        assert c.post("setup", json={**cred, "token":secrets.token_urlsafe()}).status_code == 403
        c.post("setup", json={**cred, "token":token_path.read_text()}).raise_for_status()
        job = c.post("imports", files={"files":(path.name,path.read_bytes())},
                     data={"preview":"true"}).raise_for_status().json()
        for _ in range(120):
            result = c.get("jobs/"+str(job["id"])).raise_for_status().json()
            if result["state"] not in ("queued", "running"):
                break
            time.sleep(.25)
        assert result["state"] == "succeeded", result
    else:
        assert c.get("setup/status").json()["initialized"]
        c.post("auth/login", json=cred).raise_for_status()
    assert c.get("library").json()["counts"]["local"] == 1
    assert not token_path.exists()
    item = c.get("fonts").raise_for_status().json()["items"][0]
    assert item["name"] == "Inter Variable"
    assert c.get(base+item["faces"][0]["preview"]).raise_for_status().content == path.read_bytes()
    if sys.argv[1] == "begin":
        c.patch(f"fonts/{item['id']}/personal", json={"favorite":True}).raise_for_status()
    else:
        assert item["favorite"]
PY
start
docker exec "$container" python -m app.preflight
docker exec -i "$container" python - begin < "$scratch/verify.py"
# Recreate the service with only the persistent mounts, as during an Unraid update.
docker stop --time 45 "$container" >/dev/null
docker rm "$container" >/dev/null
container=
start
docker exec -i "$container" python - end < "$scratch/verify.py"
echo 'Docker smoke test passed.'
