#!/usr/bin/env bash
set -Eeuo pipefail
source ci/registry.sh
: "${IMAGE_REPO:?}"
: "${LOCAL_IMAGE:=localhost/bluecosmos:ci}"
: "${REQUIRE_SIGNING_KEY:=0}"
: "${ENABLE_CODECS:=0}"
validate_repo "$IMAGE_REPO"
[[ $REQUIRE_SIGNING_KEY =~ ^[01]$ && $ENABLE_CODECS =~ ^[01]$ ]]
# Resolve the moving Fedora tag once and pass an immutable digest to Podman.
# Resolve Aurora's own dependency manifest once per run; no downstream pins.
base='quay.io/fedora-ostree-desktops/cosmic-atomic:45'
base_digest=$(registry_digest "$base")
validate_digest "$base_digest"
base_ref="$base@$base_digest"
manifest=$(curl --fail --silent --show-error --location --retry 3 --max-time 60 https://raw.githubusercontent.com/ublue-os/aurora/main/image-versions.yml)
resolved=$(printf '%s\n' "$manifest" | python3 ci/upstream.py)
mapfile -t refs <<< "$resolved"
[[ ${#refs[@]} == 2 ]]
echo "Building from $base_ref with ${refs[0]} and ${refs[1]}"
sudo podman build --pull=always --no-cache --arch amd64 \
    --build-arg "BASE_IMAGE=$base_ref" \
    --build-arg "AURORA_COMMON=${refs[0]}" \
    --build-arg "BREW_IMAGE=${refs[1]}" \
    --build-arg "IMAGE_REPO=$IMAGE_REPO" \
    --build-arg "REQUIRE_SIGNING_KEY=$REQUIRE_SIGNING_KEY" \
    --build-arg "ENABLE_CODECS=$ENABLE_CODECS" \
    --label "org.opencontainers.image.source=https://github.com/${GITHUB_REPOSITORY:-local/BlueCosmOS}" \
    --label "org.opencontainers.image.revision=${GITHUB_SHA:-$(git rev-parse HEAD 2>/dev/null || echo local)}" \
    --label "org.opencontainers.image.created=$(date -u +%FT%TZ)" \
    -t "$LOCAL_IMAGE" -f Containerfile .
# Independent container process, not just assertions in a successful RUN layer.
sudo podman run --rm --network=none --entrypoint /bin/bash \
    -v "$PWD/ci/smoke-image.sh:/tmp/smoke-image.sh:ro,Z" "$LOCAL_IMAGE" /tmp/smoke-image.sh
sudo podman image inspect "$LOCAL_IMAGE" --format '{{.Id}}'
