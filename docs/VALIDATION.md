# Validation and first-build gates

## Local review (2026-12-09)

Three local review passes for the revised upstream-first repository:

| Pass | Checks | Result |
|---|---|---|
| 1: static | Bash syntax, workflow YAML and permissions, TOML, SVG, image references | 6 passed |
| 2: configuration and upstream inheritance | Real OpenSSL keys, configuration preservation, manifest validation, automatic new recipe ingestion, exclusions, aliases, collisions, unsupported syntax | 13 passed |
| 3: CI shell simulation | Actual Bash CI entrypoints with simulated registry/tools, upstream manifest changes/failures, build/smoke failures, push/sign/verify/copy failures and exact-digest promotion | 15 passed in batches |

Total: 34 local tests passed in batches. The real container build, registry pulls, Just parser on the full actual image, signed pull, ISO and VM boot remain unverified. The authoring environment has no Podman/Docker/Just or registry network access. ShellCheck and the real Just parser are CI gates. The exclusion policy handles known cases and simple new recipes; it is not a proof of runtime compatibility. Unknown source structures, package changes affecting COSMIC or kernel, or parse errors fail the build. No production certification is claimed.

## First GitHub Actions run

- [ ] Static tests and ShellCheck complete.
- [ ] Runner labels and all pinned action commits resolve.
- [ ] Fedora COSMIC Atomic 45 image resolves with an x86_64 manifest.
- [ ] Aurora manifest resolves Common and Brew images; verify expected paths, payload license and recipe contents.
- [ ] All host RPMs and both Universal Blue COPR packages resolve. If `uupd` is not available for Fedora 45 in the COPR documented upstream, inspect Aurora's current package source (Terra) and upstream uupd packaging, select a signed compatible source, and review dependencies. Do not disable GPG checks or remove required smoke assertions.
- [ ] `brew-setup.service` and `uupd.timer` enable successfully. Check the actual installed uupd configuration and service names.
- [ ] `ujust --list`, merged upstream recipe parser, and independent smoke tests pass.
- [ ] `bootc container lint` passes. Inspect Fedora base metadata and kernel/boot assets if it fails.
- [ ] GHCR publication succeeds; signing key matches, signed legacy attachment is present, verification succeeds, and testing points to the signed candidate digest.
- [ ] Test signed pull on a genuine Fedora machine with the committed public key, using the policy helper and the applicable rebase command. Cosign verification alone is not proof that the deployed version of containers/image accepts the attachment. Keep signature enforcement on.

## Disposable VM gate (test exact candidate digest)

- [ ] Boot and sign in through COSMIC Greeter; verify COSMIC session, no KDE/GNOME desktops, native settings, panel, dock, file manager and terminal.
- [ ] Display configuration, workspace management, screen lock, suspend/resume, network, audio, Bluetooth (if available), and file pickers/screen sharing.
- [ ] COSMIC Store installs and launches a Flatpak from Flathub; update behavior does not attempt unsupported host mutations.
- [ ] Homebrew first-user setup completes, `brew` works without root and a simple package installs; Distrobox creates a container and exports a launcher.
- [ ] `ujust bluecosmos-status`, optional brew commands and inherited JetBrains, bbrew, aurora-cli and fonts recipes work; inspect side effects before running installer recipes.
- [ ] Verify exact booted digest, origin and trust policy. Test an update to a subsequent signed image and rollback, including the applicable rpm-ostree/bootc management behavior.
- [ ] uupd timer enabled, no competing bootc/rpm-ostree update timers; run `sudo uupd` and inspect journal for module failures. Confirm userspace updates and staged system update; verify firmware checks do not auto-flash.
- [ ] Confirm SELinux enforcing, no host package changes needed for core desktop, kernel and firmware retain expected Fedora behavior.
- [ ] Optional ISO: build workflow completes, checksum matches, UEFI boot works, interactive installation completes, origin is correct and signed update works after install. Test with disposable disks only.

## Physical laptop gate

Test dock display outputs, Ethernet, charging, Wi-Fi, suspend/resume, external display hotplug and firmware update detection. Confirm Secure Boot if used. Compare real workload performance. Keep an existing OS/backup until a known-good image is established.

## Design decisions and deferred work

- Fedora COSMIC Atomic is the base, not Aurora KDE or bare Universal Blue. Fedora's Fedora 45 desktop OCI publication is not yet the primary official distribution mechanism; upstream availability is an explicit risk.
- Resolve Common and Brew from Aurora main’s live manifest every build. Import compatible shared recipes and Brewfiles automatically; use the shared Universal Blue RPM for core `ujust` functionality. Do not claim feature parity with all Aurora recipes.
- Preserve Fedora's native kernel and OS identity. CoreOS kernel gating, additional proprietary/external modules, and major Fedora upgrades are deferred.
- Default to Fedora's native multimedia stack; optional RPM Fusion codec experiment is not tested. No graphical first-run wizard, custom COSMIC settings or replacement desktop packages.
- Publish a unique candidate first. Signed candidates advance testing only after signature verification. Stable promotion requires an explicit tested digest and manual consent. GitHub concurrency serializes registry workflows, but it can replace a pending job; direct registry writes outside Actions are not covered. A failed copy can potentially have already changed a registry tag; inspect the digest and restore a known-good signed image if necessary.
- ISO builder is manual/experimental and uses the upstream builder image tag. No actual ISO was produced locally. The source digest and checksums are included in artifacts; builder-image updates should be reviewed before relying on it for release ISOs.
- Original repository files are offered under MIT; upstream components are not relicensed by this project. Check upstream notices before redistributing images publicly.
