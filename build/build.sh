#!/usr/bin/env bash
set -Eeuo pipefail
trap 'echo "BlueCosmOS build failed at line $LINENO" >&2' ERR
: "${IMAGE_REPO:?Missing IMAGE_REPO}"
: "${BASE_IMAGE:?Missing BASE_IMAGE}"
: "${AURORA_COMMON:?Missing AURORA_COMMON}"
: "${BREW_IMAGE:?Missing BREW_IMAGE}"
[[ $(rpm -E '%fedora') == 45 ]] || { echo 'Review the Fedora release before changing base versions.' >&2; exit 1; }
[[ $(uname -m) == x86_64 ]] || { echo 'Initial release is x86_64 only.' >&2; exit 1; }
[[ ${ENABLE_CODECS:-0} =~ ^[01]$ && ${REQUIRE_SIGNING_KEY:-0} =~ ^[01]$ ]]
# Fedora Atomic image already has DNF5 on modern releases; bootstrap using
# rpm-ostree's container build mode if a future base omits it.
if ! command -v dnf5 >/dev/null; then
    rpm-ostree install dnf5 dnf5-plugins
fi

# Apply official Fedora COSMIC updates before capturing the core package baseline.
dnf5 -y --refresh --repo=fedora --repo=updates upgrade 'cosmic-*'

# Refuse accidental host kernel or COSMIC package replacement by dependencies.
base_core=$(rpm -qa --qf '%{NAME} %{EPOCHNUM}:%{VERSION}-%{RELEASE}.%{ARCH}\n' | grep -E '^(kernel(-[^ ]+)?|cosmic-[^ ]+) ' | sort)
mapfile -t packages < <(sed -E 's/#.*$//;s/^[[:space:]]+//;s/[[:space:]]+$//;/^$/d' /ctx/config/packages.txt)
for package in "${packages[@]}"; do [[ $package =~ ^[a-zA-Z0-9_.+-]+$ ]]; done
# Do not install weak desktop dependencies or perform an unrestricted distro-sync.
dnf5 -y install --setopt=install_weak_deps=False dnf5-plugins "${packages[@]}"
# Current uupd upstream and UBlue's base build document this COPR.
# Fail loudly if the Fedora 45 build is unavailable rather than silently drop tools.
dnf5 -y copr enable ublue-os/packages
copr='copr:copr.fedorainfracloud.org:ublue-os:packages'
dnf5 -y install --setopt=install_weak_deps=False --from-repo="$copr" ublue-os-just uupd
dnf5 -y copr disable ublue-os/packages
# Optional conservative RPM Fusion codec profile. No driver replacement and
# no --allowerasing. Enable only after a base image has passed CI/VM testing.
if [[ ${ENABLE_CODECS:-0} == 1 ]]; then
    dnf5 -y install "https://mirrors.rpmfusion.org/free/fedora/rpmfusion-free-release-$(rpm -E '%fedora').noarch.rpm"
    dnf5 -y install --setopt=install_weak_deps=False libavcodec-freeworld mesa-va-drivers-freeworld
fi
# Import brew's documented OCI payload. This installs first-boot setup, not
# /var/home contents; those belong on the installed machine.
[[ -s /brew/usr/share/homebrew.tar.zst ]]
cp -a /brew/. /
# Keep upstream Brewfiles as application data; no automatic application installs.
install -d /usr/share/bluecosmos/upstream /usr/share/ublue-os/homebrew
[[ -d /aurora/usr/share/ublue-os/homebrew ]]
cp -a /aurora/usr/share/ublue-os/homebrew/. /usr/share/ublue-os/homebrew/
# Import the upstream shell enhancement and Brewfile trust helpers as-is.
# Avoid copying unrelated KDE system services, settings or branded defaults.
install -d /usr/share/ublue-os/bling
cp -a /aurora/usr/share/ublue-os/bling/. /usr/share/ublue-os/bling/
install -Dm0755 /aurora/usr/bin/ublue-bling /usr/bin/ublue-bling
install -Dm0755 /aurora/usr/libexec/ublue-brew-trust-brewfile /usr/libexec/ublue-brew-trust-brewfile
# Check that the data consumed by the inherited recipes is present.
for item in cli.Brewfile fonts.Brewfile; do
    [[ -s /usr/share/ublue-os/homebrew/$item ]]
done
[[ -s /usr/share/ublue-os/bling/bling.sh ]]
cp -a /ctx/system/. /
# Temporarily keep the local custom file out of the core Just summary.
custom=/usr/share/ublue-os/just/60-custom.just
mv "$custom" /tmp/bluecosmos-custom.just
python3 /ctx/build/import-aurora.py \
    --source /aurora/usr/share/ublue-os/just \
    --dest /usr/share/bluecosmos/upstream \
    --exclusions /ctx/config/aurora-exclusions.txt \
    --custom /tmp/bluecosmos-custom.just \
    --report /usr/share/bluecosmos/aurora-exclusions.txt
mv /tmp/bluecosmos-custom.just "$custom"
install -Dm0644 /ctx/assets/mark.svg /usr/share/icons/hicolor/scalable/apps/bluecosmos.svg
install -Dm0644 /ctx/assets/mark.svg /usr/share/pixmaps/bluecosmos.svg
# Add Flathub as a static remote. Never initialize mutable /var at build time.
install -d /usr/share/flatpak/remotes.d
curl --fail --show-error --silent --location --retry 3 \
    https://dl.flathub.org/repo/flathub.flatpakrepo \
    -o /usr/share/flatpak/remotes.d/flathub.flatpakrepo
# Validate the remote before accepting it (do not weaken GPG verification).
python3 - <<'PY'
import configparser
c = configparser.ConfigParser(interpolation=None)
c.read('/usr/share/flatpak/remotes.d/flathub.flatpakrepo')
r = c['Flatpak Repo']
assert r['Url'].startswith('https://') and r['GPGKey'].strip()
PY
# Own exactly one system-update schedule. Brew setup runs on first boot;
# uupd owns subsequent Brew/Flatpak/Distrobox/host updates.
systemctl enable brew-setup.service uupd.timer
systemctl mask bootc-fetch-apply-updates.timer rpm-ostreed-automatic.timer brew-update.timer brew-upgrade.timer
python3 /ctx/build/configure.py --root / --image "$IMAGE_REPO" --key /ctx/cosign.pub \
    --require-key "${REQUIRE_SIGNING_KEY:-0}"
# Record the exact inputs selected by CI for debugging and provenance.
printf 'base=%s\naurora_common=%s\nbrew=%s\n' "$BASE_IMAGE" "$AURORA_COMMON" "$BREW_IMAGE" > /usr/share/bluecosmos/upstream-images.txt
# Just's parser validates the merged library (including duplicates and aliases).
ujust --list
current_core=$(rpm -qa --qf '%{NAME} %{EPOCHNUM}:%{VERSION}-%{RELEASE}.%{ARCH}\n' | grep -E '^(kernel(-[^ ]+)?|cosmic-[^ ]+) ' | sort)
[[ "$base_core" == "$current_core" ]] || { echo 'Unexpected kernel or COSMIC package changes' >&2; exit 1; }
# Retain Fedora's desktop packages, display manager, SELinux and kernel.
bash /ctx/ci/smoke-image.sh
# No cached RPMs, temporary build tools or mutable user state in the final image.
dnf5 clean all
# Keep native Fedora OS ID, kernel and boot assets. No manual initramfs rewrite.
