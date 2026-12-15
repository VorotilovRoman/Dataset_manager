#!/usr/bin/env bash
set -euo pipefail
root="$(cd -- "$(dirname -- "$0")/.." && pwd)"
if [[ -f "$root/.venv/Scripts/python.exe" ]]; then
    exec "$root/.venv/Scripts/python.exe" "$root/scripts/run_distribution_full.py" "$@"
fi
if [[ -x "$root/.venv/bin/python" ]]; then
    exec "$root/.venv/bin/python" "$root/scripts/run_distribution_full.py" "$@"
fi
echo "Create the project development venv first." >&2
exit 2
