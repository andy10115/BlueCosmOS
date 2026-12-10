#!/usr/bin/env bash
# Shared registry operations. No shell interpolation of untrusted workflow inputs.
set -Eeuo pipefail
validate_repo() { [[ $1 =~ ^ghcr\.io/[a-z0-9]+([-_.][a-z0-9]+)*/bluecosmos$ ]]; }
validate_digest() { [[ $1 =~ ^sha256:[0-9a-f]{64}$ ]]; }
validate_channel() { [[ $1 == testing || $1 == stable ]]; }
registry_digest() {
    skopeo inspect --format '{{.Digest}}' "docker://$1"
}
verify_digest() {
    local repo=$1 digest=$2
    validate_repo "$repo" && validate_digest "$digest" || return 2
    cosign verify --new-bundle-format=false --key cosign.pub "$repo@$digest" >/dev/null
}
# Publication only advances a mutable tag after signature verification.
# --preserve-digests refuses any reserialization that would break signatures.
promote_digest() {
    local repo=$1 digest=$2 channel=$3
    validate_repo "$repo" && validate_digest "$digest" && validate_channel "$channel" || return 2
    verify_digest "$repo" "$digest" || return
    skopeo copy --all --preserve-digests "docker://$repo@$digest" "docker://$repo:$channel" || return
    [[ $(registry_digest "$repo:$channel") == "$digest" ]] || { echo 'Published digest mismatch' >&2; return 1; }
    verify_digest "$repo" "$digest"
}
