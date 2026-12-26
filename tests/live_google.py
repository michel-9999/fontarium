"""Opt-in real network check, scoped to a disposable four-family sample."""

import os
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main() -> None:
    if sys.argv[1:] != ["--allow-network"]:
        raise SystemExit("Pass --allow-network to contact the official Google Fonts repository.")
    with tempfile.TemporaryDirectory() as work:
        for folder in ("config", "library", "inbox"):
            path = Path(work) / folder
            path.mkdir()
            os.environ["FONTARIUM_" + folder.upper() + "_DIR"] = str(path)
        os.environ.pop("GOOGLE_FONTS_API_KEY_FILE", None)
        os.environ["FONTARIUM_SECURE_COOKIES"] = "false"
        os.environ["FONTARIUM_ALLOWED_HOSTS"] = ""
        from fastapi.testclient import TestClient

        from app import core, google
        from app.main import app

        google.sync = lambda known, emit, cancelled: google._sync(known, emit, cancelled, limit=4)
        with TestClient(app, headers={"X-Fontarium": "1"}) as client:
            base = "/api/v1/"
            client.post(
                base + "setup",
                json={
                    "username": "smoke-test",
                    "password": "transient-test-only",
                    "token": core.TOKEN.read_text(),
                },
            ).raise_for_status()
            previous = []
            for run in (1, 2):
                jid = (
                    client.post(base + "providers/google/sync", json={})
                    .raise_for_status()
                    .json()["id"]
                )
                deadline = time.monotonic() + 300
                while time.monotonic() < deadline:
                    job = client.get(base + f"jobs/{jid}").raise_for_status().json()
                    if job["state"] not in ("queued", "running"):
                        break
                    time.sleep(0.5)
                else:
                    raise RuntimeError("The test sync timed out.")
                assert job["state"] == "succeeded", job["errors"]
                families = client.get(base + "fonts").raise_for_status().json()["items"]
                assert len(families) == 4
                releases = sorted((f["id"], f["release_id"]) for f in families)
                assert not previous or releases == previous
                previous = releases
                previews = [
                    f["preview"] for family in families for f in family["faces"] if f["preview"]
                ]
                assert previews and all(client.get(p).raise_for_status().content for p in previews)
                print(
                    f"Sync {run} passed with {len(families)} families and {len(previews)} local previews."
                )


if __name__ == "__main__":
    main()
