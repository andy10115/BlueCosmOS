<p align="center"><img src="assets/mark.svg" width="112" alt="BlueCosmOS orbit mark"></p>
<h1 align="center">BlueCosmOS</h1>
<p align="center">A COSMIC-native atomic workstation, with selected Universal Blue and Aurora conveniences.</p>

> Initial engineering release. The repository has passed local static and simulated CI tests. A real image build, installer build and VM boot must still pass before this project should be considered stable. Do not rebase your only working machine first.

## Philosophy

Fedora owns the native COSMIC desktop, its packages, kernel and security updates. Universal Blue and Aurora provide selected workstation conveniences. BlueCosmOS owns the small, reviewable delta. No KDE or GNOME desktop is added. No custom kernel or separate DX image is required.

| Component | Implementation |
|---|---|
| Base | Fedora COSMIC Atomic 45, x86_64; resolved to a digest per build |
| Desktop | Fedora's existing COSMIC session, greeter, applications and portals |
| System updates | bootc, with uupd coordinating system and userspace updates |
| Applications | Flatpak with Flathub; Homebrew and Distrobox for CLI/development |
| Convenience | Universal Blue `ujust` RPM, Aurora Common recipes imported at build time, BlueCosmOS-specific recipes |
| Release channels | `testing` after successful build and signing; manually approved `stable` |
| Branding | BlueCosmOS name and original SVG mark; Fedora OS identity retained for compatibility |
| Installer | Experimental manual Anaconda ISO workflow; optional |

The default is intentionally conservative. CoreOS kernel gating, custom kernel modules, additional codec/driver replacements and graphical onboarding can be implemented as discrete follow-up changes. Optional RPM Fusion codecs are available behind `ENABLE_CODECS=1` (not yet build-tested). The complete Aurora KDE tree is not imported. The build checks that every installed kernel and COSMIC RPM retains the exact version present in the Fedora base; a mismatch blocks publication. Other Aurora host tooling (e.g. its KDE onboarding, DX images and custom hardware modules) is not included.

## 1. Create your repository

1. Extract the ZIP. Create an **empty** GitHub repository named `BlueCosmOS` (public is simplest for GHCR and ISO distribution). Do not initialize it with a separate README.
2. In the extracted folder, create a Cosign key pair using a trusted installation of [Cosign](https://docs.sigstore.dev/cosign/system_config/installation/). Use a strong passphrase and keep a protected backup of the private key; do not share it.

```bash
cosign generate-key-pair
```

3. In GitHub, open **Settings → Secrets and variables → Actions → New repository secret**. Add `SIGNING_SECRET` containing the **entire** `cosign.key` file, and `SIGNING_PASSWORD` containing its passphrase. If using an unencrypted key, omit the password secret; an encrypted key is preferred. The public key `cosign.pub` must be committed. **Never commit `cosign.key`.** The ignore rules exclude keys, but check `git status` before committing. The public key is intentionally not included in this ZIP.
4. Push the repository. Replace `YOUR-OWNER` with your account or organization. You can also use a graphical Git client to perform these steps.

```bash
git init -b main
git add .
git status --short
git commit -m "Initial BlueCosmOS image and CI"
git remote add origin https://github.com/YOUR-OWNER/BlueCosmOS.git
git push -u origin main
```

5. Ensure Actions are enabled. The build workflow requests `packages: write` for the publishing job only. Organization policies must permit this. The workflow derives `ghcr.io/<lowercase-owner>/bluecosmos` automatically; no source edits required. It will run on the push to main, or manually through **Actions → Build BlueCosmOS → Run workflow**. A pull request builds without access to signing secrets or publication permissions.
6. After the first successful push, open the GHCR package settings and set package visibility to **public** if you intend to pull anonymously or generate installers. GitHub repository visibility alone does not guarantee package visibility. If the package already exists, grant this repository access to it.

## 2. The first build

The build runs on GitHub-hosted x86_64 Ubuntu. It installs Podman and Skopeo, resolves Fedora's upstream tag, builds against that digest, executes `bootc container lint`, and starts a separate no-network smoke-test container. Only a main-branch build may publish. The unique candidate tag is `build-<run-id>-<attempt>`; the build summary records its immutable digest. It signs using Cosign's legacy attachment format for containers/image compatibility, verifies, then updates `testing` without changing the digest. An unsigned or failed candidate does not advance a channel. A failed registry operation after a tag write is reported as a failure, not claimed to have been atomically undone.

Scheduled builds track Fedora 45 updates daily. Every CI build fetches Aurora main’s `image-versions.yml` and uses the exact Common/Brew digests selected upstream. No downstream digest updates are required. This follows Aurora main, not necessarily its current stable release. New compatible recipes are imported automatically; the exclusion policy is `config/aurora-exclusions.txt`. The image labels and `/usr/share/bluecosmos/upstream-images.txt` record the selected upstreams. There is no automatic Fedora 46 migration. Major release changes require reviewing the base, COPRs, installer and package manifest.

**First-build failure triage:** see [docs/VALIDATION.md](docs/VALIDATION.md) and the build logs. In particular, confirm the Fedora 45 COSMIC OCI tag, the Aurora manifest and resolved Common/Brew images, the COPR package availability, and the upstream payload paths. They could not be fetched from the authoring environment. If upstream versions or layouts change, fix the source references rather than suppressing failing checks.

## 3. Test the signed image in a VM first

Start with a fresh Fedora COSMIC Atomic VM, preferably one whose firmware mode matches your laptop (UEFI). Fedora's existing installer is the fallback if the experimental BlueCosmOS ISO fails. Keep a snapshot and pin the existing deployment after checking its index:

```bash
rpm-ostree status
sudo ostree admin pin 0
```

Obtain the committed public key and the `build/configure.py` from **your own trusted local clone**. Review the script; do not run an untrusted remote script as root. From that clone:

```bash
# Substitute the real lowercase GHCR owner.
IMAGE=ghcr.io/your-owner/bluecosmos
sudo python3 build/configure.py --trust-only --image "$IMAGE" --key cosign.pub
```

The helper extends the existing `/etc/containers/policy.json` only for this image repository, adds its public key and legacy Sigstore attachment settings, and preserves the original policy in `policy.json.bluecosmos-backup`. It does not globally disable image verification. If you already have custom registries.d definitions for this exact repository, inspect them for duplicates first. The installed image also includes its own scoped trust configuration. Do not use `--insecure` or an unsigned rebase as a shortcut.

Optional independent verification from a machine with Cosign installed:

```bash
cosign verify --new-bundle-format=false --key cosign.pub "$IMAGE:testing"
```

For a **bootc-managed** installation:

```bash
sudo bootc switch --enforce-container-sigpolicy "$IMAGE:testing"
systemctl reboot
```

For a **conventional rpm-ostree-managed** Fedora COSMIC Atomic installation, use its signed OCI rebase mechanism instead:

```bash
sudo rpm-ostree rebase "ostree-image-signed:docker://$IMAGE:testing"
systemctl reboot
```

Do not run both switch commands. The Fedora 45 bootable desktop containers are an upstream experimental/unofficial distribution path as documented by Fedora at the time of authoring; signed migration between deployment modes must be verified in the VM. If bootc reports that the host is not managed by bootc, use the rpm-ostree flow and verify the resulting bootc update path before proceeding. If it fails, stop and inspect the error instead of weakening trust.

After reboot, use `bootc status`, `rpm-ostree status` where applicable, `ujust --list`, and `systemctl is-enabled uupd.timer brew-setup.service`. Compare the **booted digest** against the build summary. If `testing` moved, rebase/switch to the recorded candidate tag or exact digest before testing. A candidate pinned by digest is not a moving update channel. Check the [VM checklist](docs/VALIDATION.md). To return to the previous deployment, use the boot menu or the applicable `sudo bootc rollback` / `sudo rpm-ostree rollback` command, then reboot. Rollback does not roll back mutable user data or every change in `/etc` or `/var`.

## 4. Promote a known-good build

Go to **Actions → Promote tested image to stable → Run workflow**. Enter the exact `sha256:…` from the successful build summary and check the tested/approved box. The workflow verifies the signed digest and copies it to `stable` with digest preservation, rather than rebuilding it. It also supports restoring a previously signed known-good digest. The first stable channel does not exist until promotion. Use the signed rebase instructions with `:stable` to follow this channel. No workflow automatically promotes a new build to stable.

## 5. Build an ISO (optional)

Once the desired GHCR channel is published and public, open **Actions → Build experimental installer ISO → Run workflow** and choose `testing` or `stable`. The workflow uses upstream `bootc-image-builder-action` and the Anaconda ISO type, verifies the selected signature, and uploads the ISO, checksum and source digest as a GitHub Actions artifact (7-day retention). The action checks that the channel digest did not change during the build. It is a manual workflow to avoid large artifacts on every update. The ISO configuration is minimal, interactive, and contains no automatic disk erasure or baked-in credentials.

This workflow is experimental, has not been run in the authoring environment, and is not needed to use BlueCosmOS. Boot and install the ISO in a disposable VM before trying real hardware. After installing, verify the origin and signature policy and explicitly switch to the signed channel if necessary. An ISO checksum proves download integrity, not that an ISO is trusted unless obtained from a trusted source. Secure Boot support is separate from OCI signature verification; verify on the target.

## 6. Daily use

The native COSMIC desktop is left intact. Use COSMIC Store for Flatpak applications. The system image adds the Flathub repository definition without writing to `/var` at build time. Homebrew setup uses the upstream first-user mechanism (normally UID 1000). No development tools are installed into the user's home automatically; the optional Brewfile is a deliberate user action.

| Command | Purpose |
|---|---|
| `ujust bluecosmos-status` | Inspect deployment state |
| `ujust bluecosmos-update` | Request the unified updater |
| `ujust bluecosmos-rollback` | Stage previous bootc deployment (reboot required) |
| `ujust bluecosmos-brew-setup` | Retry the upstream Homebrew setup service |
| `ujust bluecosmos-brew-bundle` | Install optional CLI/development tools through Homebrew |
| `ujust install-jetbrains-toolbox` | Upstream Aurora recipe, imported under its original name |
| `ujust bbrew` | Upstream Aurora curated Brewfiles (review contents before installation) |
| `ujust install-fonts` | Upstream Aurora fonts recipe |
| `ujust aurora-cli` | Optional upstream shell enhancement |
| `ujust bluecosmos-flathub` | Add Flathub to the current user's remotes if desired |

The underlying Universal Blue recipe library includes commands intended for other images; do not assume every upstream recipe is appropriate for BlueCosmOS. Use reviewed `bluecosmos-*` commands first. New Aurora recipes are inherited by default from its shared `just/*.just` files, excluding known incompatible names, KDE commands and collisions with core recipes. The merged library is parsed in CI. Recipe runtime compatibility is not guaranteed merely by successful parsing; review new commands and their helper requirements before using them. The build imports Brewfiles, Aurora’s shell enhancement files, and the Brewfile trust helper as upstream payloads, but never installs their app lists or changes a user’s shell automatically. COSMIC Store host RPM/package update UI behavior is not yet verified; system updates should be performed through uupd/bootc rather than mutable host transactions.

## 7. Maintenance

- Add/remove workstation packages in `config/packages.txt`; add custom system files under `system/`.
- Keep COSMIC desktop packages in Fedora's control. Avoid replacing the greeter/portals or installing a second desktop.
- Only maintain exceptions in `config/aurora-exclusions.txt` and the host dependencies in `config/packages.txt`. Inspect `/usr/share/bluecosmos/aurora-exclusions.txt` for the exclusions applied in each build. The upstream manifest and recipe bodies are fetched automatically.
- Optional codec experiment: set Actions repository variable `ENABLE_CODECS` to `1` (default `0`). This opts into RPM Fusion Free `libavcodec-freeworld` and `mesa-va-drivers-freeworld`; Fedora/third-party package conflicts may need resolving. Do not use `--allowerasing` blindly. Test before stable promotion.
- Run local tests with Python 3.11+ and PyYAML, Bash, OpenSSL, and Git. `python3 -m unittest discover -s tests -v`. CI also runs ShellCheck. To build locally on a machine with Podman/Skopeo: `IMAGE_REPO=ghcr.io/your-owner/bluecosmos bash ci/build-image.sh` (does not publish; set `REQUIRE_SIGNING_KEY=1` to require the committed key).
- The CI image is x86_64 only. No NVIDIA variant, external modules, custom Secure Boot keys or automatic installation of proprietary drivers are included.

## Upstreams and credits

Independent personal project; not an official Fedora, System76, Aurora or Universal Blue product. [Fedora COSMIC Atomic](https://fedoraproject.org/atomic-desktops/cosmic/), [Aurora](https://github.com/ublue-os/aurora), [Aurora common](https://github.com/get-aurora-dev/common), [Universal Blue packages](https://github.com/ublue-os/packages), [brew](https://github.com/ublue-os/brew), [uupd](https://github.com/ublue-os/uupd), [image-template](https://github.com/ublue-os/image-template), and [bootc-image-builder](https://github.com/osbuild/bootc-image-builder) provide the upstream work. Imported components retain their upstream licenses. The BlueCosmOS repository's original code and SVG mark are MIT licensed; Fedora, COSMIC, Aurora and Universal Blue names and marks belong to their respective projects.
