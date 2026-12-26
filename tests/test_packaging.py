"""Deployment contract across the source image, Compose and Unraid."""

import json
import re
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

import yaml

root = Path(__file__).resolve().parents[1]
registry = "ghcr.io/michel-9999/fontarium:latest"


def test_locked_build_inputs():
    required = set((root / "requirements.in").read_text().lower().splitlines())
    for name in ("requirements.txt", "requirements-dev.txt"):
        lines = (root / name).read_text().splitlines()
        for line in lines:
            if not line or line.startswith("#") or line == "-r requirements.txt":
                continue
            assert re.fullmatch(r"[a-zA-Z0-9._-]+==[\w.+-]+ --hash=sha256:[a-f0-9]{64}", line)
            if name == "requirements.txt":
                required.discard(line.split()[0].lower())
    assert not required, "Refresh the production lock after changing requirements.in"
    for parent in (root / "frontend", root / "tests/e2e"):
        lock = json.loads((parent / "package-lock.json").read_text())
        pkg = json.loads((parent / "package.json").read_text())
        for field in ("dependencies", "devDependencies"):
            assert lock["packages"][""].get(field) == pkg.get(field)


def test_source_image():
    image = (root / "Dockerfile").read_text()
    assert "npm ci" in image and "npm run build" in image
    assert "--require-hashes" in image and "USER 99:100" in image
    assert "COPY --from=client /build/dist/ ./frontend/dist/" in image
    for line in image.splitlines():
        if line.startswith("COPY ") and not line.startswith("COPY --from="):
            for source in line.split()[1:-1]:
                assert (root / source).exists(), line
                assert source not in ("frontend/dist/", "wheels/")
    for path in ("static/alpine.png", "fonts/Fraunces.woff2", "fonts/Inter.woff2"):
        assert (root / "frontend/public" / path).stat().st_size > 100
    subprocess.run(["bash", "-n", str(root / "tests/container-smoke.sh")], check=True)


def test_deployment_settings():
    xml = ET.parse(root / "docker/unraid/my-Fontarium.xml")
    assert xml.findtext("Repository") == registry
    assert xml.findtext("Privileged") == "false"
    assert xml.find('.//Config[@Type="Port"][@Target="8080"]').text == "8765"
    assert xml.find('.//Config[@Target="/inbox"]').get("Mode") == "ro"
    for name in ("compose.yaml", "compose.dev.yaml"):
        spec = yaml.safe_load((root / name).read_text())
        service = spec["services"]["fontarium"]
        if name == "compose.yaml":
            assert service["image"] == registry and "build" not in service
        else:
            assert service["image"] == "fontarium:dev" and service["build"] == "."
        assert service["read_only"]
        assert service["cap_drop"] == ["ALL"]
        assert "no-new-privileges:true" in service["security_opt"]
        assert len(service["volumes"]) == 3
        for target in (":/config", ":/library", ":/inbox:ro"):
            assert any(mount.endswith(target) for mount in service["volumes"])
