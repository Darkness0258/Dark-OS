#!/usr/bin/env bash
# Build the modular Dark-OS pacman packages and publish a local repository.
#
# Usage:
#   bash packaging/build-repo.sh /path/to/repo-out
#
# Optional signing (recommended for published releases):
#   DARKOS_GPG_KEY=<key-fingerprint> bash packaging/build-repo.sh /path/to/repo-out
#
# Hosting is free via GitHub Pages or GitHub Releases (no paid service needed).
# Refuses to silently weaken signature policy when DARKOS_GPG_KEY is set.
set -Eeuo pipefail

if (($# != 1)); then
    printf 'Usage: %s /path/to/repo-output-dir\n' "$0" >&2
    exit 2
fi

project_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
out_dir="$(mkdir -p -- "$1" && cd -- "$1" && pwd)"
arch_dir="${out_dir}/x86_64"
mkdir -p -- "${arch_dir}"

readonly packages=(
    darkos-shell
    darkos-apps
    darkos-config
    darkos-settings
    darkos-security
    darkos-store
    darkos-installer
    darkos-meta
)

for cmd in makepkg repo-add sha256sum; do
    if ! command -v "${cmd}" >/dev/null 2>&1; then
        printf 'Required packaging command not found: %s\n' "${cmd}" >&2
        exit 127
    fi
done

work_root="$(mktemp -d /tmp/darkos-pkgbuild.XXXXXX)"
cleanup() { rm -rf -- "${work_root}"; }
trap cleanup EXIT

export DARKOS_SOURCE_ROOT="${project_dir}"
built_pkgs=()

build_one() {
    local pkg="$1"
    local src="${project_dir}/packaging/${pkg}"
    local stage="${work_root}/${pkg}"
    mkdir -p -- "${stage}"
    cp -a -- "${src}/PKGBUILD" "${stage}/PKGBUILD"
    if (( EUID == 0 )); then
        if ! id nobody >/dev/null 2>&1; then
            printf 'Cannot drop privileges to build as non-root user.\n' >&2
            exit 1
        fi
        chown -R nobody:nobody -- "${stage}"
        su -s /bin/bash nobody -c "cd '${stage}' && DARKOS_SOURCE_ROOT='${project_dir}' PKGDEST='${arch_dir}' makepkg -f --nodeps --noconfirm"
    else
        (cd -- "${stage}" && DARKOS_SOURCE_ROOT="${project_dir}" PKGDEST="${arch_dir}" makepkg -f --nodeps --noconfirm)
    fi
}

for pkg in "${packages[@]}"; do
    printf 'Building %s...\n' "${pkg}"
    build_one "${pkg}"
done

mapfile -t built_pkgs < <(find "${arch_dir}" -maxdepth 1 -type f -name 'darkos-*.pkg.tar.*' ! -name '*.sig' | sort)
if [[ "${#built_pkgs[@]}" -lt "${#packages[@]}" ]]; then
    printf 'Expected at least %d built packages, found %d.\n' "${#packages[@]}" "${#built_pkgs[@]}" >&2
    exit 1
fi

repo_args=()
if [[ -n "${DARKOS_GPG_KEY:-}" ]]; then
    command -v gpg >/dev/null 2>&1 || {
        printf 'DARKOS_GPG_KEY is set but gpg is not installed.\n' >&2
        exit 127
    }
    for pkgfile in "${built_pkgs[@]}"; do
        rm -f -- "${pkgfile}.sig"
        gpg --batch --yes --detach-sign --local-user "${DARKOS_GPG_KEY}" "${pkgfile}"
    done
    repo_args+=(--sign --key "${DARKOS_GPG_KEY}")
fi

rm -f -- "${arch_dir}/darkos.db"* "${arch_dir}/darkos.files"*
repo-add "${repo_args[@]}" "${arch_dir}/darkos.db.tar.gz" "${built_pkgs[@]}"

(
    cd -- "${arch_dir}"
    sha256sum darkos-*.pkg.tar.* darkos.db.tar.gz > SHA256SUMS
)
printf 'Dark-OS package repository built at %s (%d packages).\n' "${arch_dir}" "${#built_pkgs[@]}"
