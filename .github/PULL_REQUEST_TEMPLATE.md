## Summary

<!-- Briefly describe the user-visible or engineering change and why it is needed. -->

## Related issue

<!-- e.g. Fixes #123, or "N/A — maintenance / docs". -->

## Type of change

- [ ] Bug fix
- [ ] Feature / enhancement
- [ ] Security / hardening
- [ ] Build / CI / installer
- [ ] Documentation
- [ ] Tests only

## Validation performed

<!-- List the exact commands you ran and their real outcomes. -->

- [ ] `python3 ci/test-no-conflict-markers.py`
- [ ] `bash -n <modified shell scripts>`
- [ ] `python3 -m py_compile <modified Python scripts>`
- [ ] Relevant `ci/test-*.py` / `ci/test-*.sh` tests (list below)
- [ ] `python3 tools/gen-theme.py --check` (if palette/theme files changed)
- [ ] Full `sudo bash build-iso.sh` + `bash ci/verify-iso.sh out/darkos.iso` (required for packaging, permission, installer, or boot-payload changes)
- [ ] Boot / install tested in QEMU or VMware
- [ ] Tested on physical hardware

```text
Paste key command outputs or test counts here.
```

### Screenshots / VM notes (if applicable)

<!-- Attach screenshots for UI, shell, or installer changes, and note firmware/GPU/3D acceleration settings. -->

### Unverified scope

<!-- Explicitly state anything you could not test (e.g. real Hyprland compositor, physical hardware, live pacman/Flatpak, Calamares install). -->

## Checklist

- [ ] Shell scripts and text files use LF (`\n`) line endings only (no CRLF).
- [ ] Executable scripts retain git mode `100755` and a `#!` shebang.
- [ ] New apps or shell/void modules are registered in `build-iso.sh`, `profiledef.sh`, and `ci/verify-iso.sh` (`ci/test-registration.py`).
- [ ] New test files under `ci/test-*` are added to `.github/workflows/build-iso.yml` (`ci/test-ci-coverage.py`).
- [ ] New tests were verified to fail against the unpatched behavior.
- [ ] Runtime package-signature checks (`TrustAll` ban) and restrictive modes (`/etc/shadow`, `/etc/gshadow`, `/root/.gnupg`, `/etc/sudoers.d`) are preserved.
- [ ] Documentation (`README.md`, `docs/STATUS.md`, `TESTING-MANUAL.md`) is updated if behavior or verification status changed.
