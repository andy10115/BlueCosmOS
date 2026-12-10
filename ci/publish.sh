#!/usr/bin/env bash
set -Eeuo pipefail
source ci/registry.sh
: "${IMAGE_REPO:?}" "${LOCAL_IMAGE:?}" "${GITHUB_RUN_ID:?}" "${GITHUB_RUN_ATTEMPT:?}" "${COSIGN_PRIVATE_KEY:?}"
validate_repo "$IMAGE_REPO"
[[ $GITHUB_RUN_ID =~ ^[0-9]+$ && $GITHUB_RUN_ATTEMPT =~ ^[0-9]+$ ]]
[[ -s cosign.pub ]]
# Confirm the repository's public key matches the secret before uploading.
# cosign public-key accepts env:// just like cosign sign.
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cosign public-key --key env://COSIGN_PRIVATE_KEY | openssl pkey -pubin -outform DER > "$tmp/public.der"
openssl pkey -pubin -in cosign.pub -outform DER | cmp - "$tmp/public.der"
candidate="build-${GITHUB_RUN_ID}-${GITHUB_RUN_ATTEMPT}"
digestfile="$tmp/digest"
# Candidate is unique; the production-facing tags are untouched on failure.
sudo podman push --authfile "$HOME/.docker/config.json" --digestfile "$digestfile" \
    "$LOCAL_IMAGE" "docker://$IMAGE_REPO:$candidate"
digest=$(cat "$digestfile")
validate_digest "$digest"
[[ $(registry_digest "$IMAGE_REPO:$candidate") == "$digest" ]]
# Legacy attachment is required by containers/image / bootc at present.
cosign sign -y --new-bundle-format=false --use-signing-config=false \
    --key env://COSIGN_PRIVATE_KEY "$IMAGE_REPO@$digest"
verify_digest "$IMAGE_REPO" "$digest"
promote_digest "$IMAGE_REPO" "$digest" testing
printf 'digest=%s\n' "$digest" >> "${GITHUB_OUTPUT:?}"
# shellcheck disable=SC2016
printf '### BlueCosmOS testing\n\n`%s@%s`\n\nCandidate: `%s`. Test in a VM before manually promoting this exact digest to stable.\n' "$IMAGE_REPO" "$digest" "$candidate" >> "${GITHUB_STEP_SUMMARY:?}"
