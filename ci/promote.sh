#!/usr/bin/env bash
set -Eeuo pipefail
source ci/registry.sh
: "${IMAGE_REPO:?}" "${PROMOTE_DIGEST:?}"
validate_repo "$IMAGE_REPO" && validate_digest "$PROMOTE_DIGEST"
# A digest is explicit. Require confirmation in the workflow UI and a signed
# digest from this repository, not necessarily today's testing tag (rollbacks).
promote_digest "$IMAGE_REPO" "$PROMOTE_DIGEST" stable
# shellcheck disable=SC2016
printf '### BlueCosmOS stable\n\n`%s@%s`\n' "$IMAGE_REPO" "$PROMOTE_DIGEST" >> "${GITHUB_STEP_SUMMARY:?}"
