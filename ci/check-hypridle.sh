#!/usr/bin/env bash
# usage: check-hypridle.sh FILE   (exit 1 if a dpms line is not an explicit "on")
set -Eeuo pipefail
[[ -r "${1:-}" ]] || { printf 'check-hypridle: cannot read %s\n' "${1:-<no file>}" >&2; exit 2; }
bad="$(grep -E '^[^#]*dpms' "$1" | grep -vE 'dpms[ ]+on\b|action *= *"(enable|on)"' || true)"
if [[ -n "$bad" ]]; then
    printf 'hypridle must not disable outputs while hyprlock owns the session lock:\n%s\n' "$bad" >&2
    exit 1
fi
