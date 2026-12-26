# Security Policy

## Support status

Dark-OS is an **experimental, pre-alpha** Arch Linux-based operating system profile under active development.

| Version / Branch | Security support status |
| --- | --- |
| `main` (development) | Best-effort fixes by volunteer maintainer(s); **no guaranteed SLA or response time** |
| Latest CI build release (e.g. `v203`) | Point-in-time snapshot of `main`; not separately backported or patched |
| Older tags / builds | Unsupported |

Do **not** deploy Dark-OS on production systems, critical infrastructure, or machines holding sensitive data without independent review.

---

## Reporting a vulnerability privately

**Please do not report security vulnerabilities, exploit code, or unpatched configuration weaknesses in public GitHub issues, pull requests, or discussions.**

### Preferred method: GitHub Private Vulnerability Reporting

1. Open the repository's **[Security](https://github.com/Darkness0258/Dark-OS/security)** tab on GitHub.
2. Select **Advisories** → **Report a vulnerability** to submit a private draft advisory visible only to repository maintainers.

> **Availability note:** As of 2026-12-26, GitHub Private Vulnerability Reporting is **not yet enabled** in the repository settings. Until the maintainer enables it (*Settings → Code security → Private vulnerability reporting*), please **do not** post exploit details publicly. Instead, you may open a minimal, non-sensitive issue asking the maintainer to enable Private Vulnerability Reporting or provide a private contact channel — with **no** vulnerability details, paths, payloads, or proof-of-concept steps included.

Do not invent or send sensitive reports to unverified third-party email addresses.

---

## What to include in a private report

When submitting a report through a private channel, please include as much of the following as you can:

- **Summary:** A short description of the vulnerability and its potential impact.
- **Affected component / file(s):** Specific path(s), script(s), systemd unit(s), Calamares module(s), or package config(s) involved.
- **Version:** Commit SHA, release tag (e.g. `v203`), or output of `cat /etc/darkos-build-sha`.
- **Environment:** Live ISO vs. installed system, VM vs. bare metal, and relevant package versions (`hyprctl version`, kernel version).
- **Reproduction steps:** Minimal steps or safe proof of concept to verify the issue without harming third-party systems.
- **Suggested mitigation** (optional): Any ideas for fixing or narrowing the issue.

---

## Responsible disclosure expectations

- Give the maintainer reasonable time to investigate and address the issue before sharing technical details publicly.
- Do **not** access, modify, or destroy data belonging to other users or third-party systems.
- Do **not** publish exploit scripts, bypassed sudoers/polkit rules, hardcoded credential discoveries, or step-by-step attack instructions in public issues or comments before a fix is released and agreed upon.
- Coordinated credit can be included in release notes or advisories if you wish.

---

## Security limitations and known boundaries

Because Dark-OS is experimental and maintained on a best-effort basis, reporters and users should be aware of the following honest limits:

- **No formal audit or warranty:** Dark-OS has not undergone an independent security audit and carries no security certification.
- **No response-time guarantee:** Fixes are triaged as maintainer time permits; there is no guaranteed turnaround or bounty program.
- **Live ISO vs. installed system:** On the live ISO only, `airootfs/etc/sudoers.d/darkos` grants passwordless `sudo` for installation convenience. Both `sshd.service` and `darkos-live-ssh-fw.service` are opt-in only (not auto-enabled on boot), `darkos-live-ssh-fw.service` has no `[Install]` target and is guarded by `ConditionPathExists=/run/archiso`, and `airootfs/etc/ssh/sshd_config.d/20-darkos-live.conf` enforces key-only authentication with password and root logins disabled. `airootfs/etc/nftables.conf` defaults to dropping inbound traffic with no unconditional `tcp dport 22 accept` rule, and Calamares `shellprocess@live-cleanup.conf` removes the live sudoers entry, autologin config, live-only SSH units/wants, and `20-darkos-live.conf` on installed systems.
- **Third-party package repositories:** `pacman.conf` enables `[chaotic-aur]` and `[blackarch]` with `SigLevel = Required DatabaseOptional`. Upstream vulnerabilities in Arch Linux, BlackArch, Chaotic-AUR, Hyprland, Calamares, or bundled applications should also be reported to the respective upstream project.
- **Store scanning limits:** `pacman`/AUR installs are routed through ClamAV-based Shield checks (`darkos-store-gated-install.py` / `darkos-store-gated-aur-install.py`), whereas Flatpak installs rely on Flatpak's signature verification and sandboxing and are explicitly labelled **Unscanned**.
- **Unwired desktop sandboxing:** `darkos-sandbox-launch.py` (bubblewrap wrapper) exists in the repository but is not currently wired into any `.desktop` launcher pending live Wayland verification.
- **Signed-package checks enforced in CI:** `ci/verify-iso.sh` rejects `TrustAll` in the packaged runtime `pacman.conf` and validates sensitive modes (`/etc/shadow`, `/etc/gshadow`, `/root/.gnupg`, `/etc/sudoers.d`).
- **Authorized use only:** Optional BlackArch security tool groups are provided strictly for lawful administration, research, and testing on systems you own or have explicit permission to test.
