#!/usr/bin/env bash
# Called only by the publishing step, after the image passes its smoke test.
set -euo pipefail

version=$(docker image inspect fontarium:ci --format '{{index .Config.Labels "org.opencontainers.image.version"}}')
[[ "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]
[[ "$(node -p "require('./frontend/package.json').version")" == "$version" ]]
grep -Fxq "VERSION = \"$version\"" app/core.py

case "$GITHUB_EVENT_NAME:$GITHUB_REF" in
  push:refs/heads/develop) tags=(develop) ;;
  "push:refs/heads/release/$version"|"workflow_dispatch:refs/heads/main") tags=("$version" latest) ;;
  "release:refs/tags/v$version")
    [[ "$RELEASE_TAG" == "v$version" ]]
    tags=("$version" latest) ;;
  *) echo "Ref and version do not match a publishing channel." >&2; exit 1 ;;
esac
repo="ghcr.io/${GITHUB_REPOSITORY,,}"
export DOCKER_CONFIG
DOCKER_CONFIG=$(mktemp -d)
trap 'rm -rf -- "$DOCKER_CONFIG"' EXIT
printf '%s' "$GH_TOKEN" | docker login ghcr.io -u "$GITHUB_ACTOR" --password-stdin
unset GH_TOKEN
for tag in "${tags[@]}"; do
  docker tag fontarium:ci "$repo:$tag"
  docker push "$repo:$tag"
  echo "Published $repo:$tag from $GITHUB_SHA" >> "$GITHUB_STEP_SUMMARY"
done
