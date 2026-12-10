#!/usr/bin/env bash
set -Eeuo pipefail
# These assertions run in both the build and a separate CI-created container.
for package in cosmic-session cosmic-comp cosmic-greeter kernel-core ublue-os-just uupd distrobox; do
    rpm -q "$package"
done
for package in plasma-desktop gnome-shell; do
    if rpm -q "$package" >/dev/null 2>&1; then
        echo "Unexpected second desktop: $package" >&2; exit 1
    fi
done
for cmd in bootc rpm-ostree ujust just flatpak fwupdmgr podman; do command -v "$cmd"; done
[[ $(systemctl get-default) == graphical.target ]]
# Do not replace Fedora's own display manager/greeter configuration.
[[ -s /usr/share/wayland-sessions/cosmic.desktop ]] || find /usr/share/wayland-sessions -iname '*cosmic*.desktop' -print -quit | grep -q .
[[ $(systemctl is-enabled uupd.timer) == enabled ]]
[[ $(systemctl is-enabled brew-setup.service) == enabled ]]
for unit in bootc-fetch-apply-updates.timer rpm-ostreed-automatic.timer brew-update.timer brew-upgrade.timer; do
    [[ $(systemctl is-enabled "$unit" 2>/dev/null || :) == masked ]]
done
[[ -s /usr/share/homebrew.tar.zst && -s /usr/share/flatpak/remotes.d/flathub.flatpakrepo ]]
[[ -s /usr/share/icons/hicolor/scalable/apps/bluecosmos.svg ]]
grep -qx 'ID=fedora' /usr/lib/os-release || grep -qx 'ID="fedora"' /usr/lib/os-release
recipes=$(ujust --summary)
for recipe in install-jetbrains-toolbox bbrew aurora-cli install-fonts; do
    grep -Fx "$recipe" <<< "$(tr ' ' '\n' <<< "$recipes")" >/dev/null
done
[[ -x /usr/bin/ublue-bling && -x /usr/libexec/ublue-brew-trust-brewfile ]]
ujust --list
[[ -f /usr/share/bluecosmos/aurora-exclusions.txt ]]
