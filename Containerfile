# Fedora owns COSMIC; BlueCosmOS owns only the delta.
ARG BASE_IMAGE=quay.io/fedora-ostree-desktops/cosmic-atomic:45
# CI resolves these inputs from Aurora main at every build. Local defaults follow the moving upstream tags.
ARG AURORA_COMMON=ghcr.io/get-aurora-dev/common:latest
ARG BREW_IMAGE=ghcr.io/ublue-os/brew:latest
FROM ${AURORA_COMMON} AS aurora-common
FROM ${BREW_IMAGE} AS brew
FROM scratch AS ctx
COPY . /
FROM ${BASE_IMAGE}
ARG BASE_IMAGE
ARG AURORA_COMMON
ARG BREW_IMAGE
ARG IMAGE_REPO=ghcr.io/local/bluecosmos
ARG ENABLE_CODECS=0
ARG REQUIRE_SIGNING_KEY=0
LABEL containers.bootc="1" \
      org.opencontainers.image.title="BlueCosmOS" \
      org.opencontainers.image.description="A COSMIC-native Fedora Atomic workstation with selected Universal Blue and Aurora tooling" \
      org.opencontainers.image.base.name="${BASE_IMAGE}" \
      org.opencontainers.image.vendor="BlueCosmOS"
# Import upstream recipe files and supporting Brewfiles; filter incompatibilities.
# Never copy Aurora's entire shared tree: it contains Plasma configuration.
RUN --mount=type=bind,from=ctx,source=/,target=/ctx,ro \
    --mount=type=bind,from=aurora-common,source=/system_files/shared,target=/aurora,ro \
    --mount=type=bind,from=brew,source=/system_files,target=/brew,ro \
    --mount=type=tmpfs,target=/tmp \
    --mount=type=tmpfs,target=/var/log \
    IMAGE_REPO="${IMAGE_REPO}" ENABLE_CODECS="${ENABLE_CODECS}" REQUIRE_SIGNING_KEY="${REQUIRE_SIGNING_KEY}" \
    BASE_IMAGE="${BASE_IMAGE}" AURORA_COMMON="${AURORA_COMMON}" BREW_IMAGE="${BREW_IMAGE}" \
    bash /ctx/build/build.sh
RUN bootc container lint
