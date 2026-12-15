#!/usr/bin/env bash
# Windows Git Bash entry point. Python 3.12 must already be installed.
set -euo pipefail
root="$(cd -- "$(dirname -- "$0")" && pwd)"
if command -v py >/dev/null 2>&1; then
    exec py -3.12 "$root/scripts/install_windows.py" "$@"
fi
exec python "$root/scripts/install_windows.py" "$@"
