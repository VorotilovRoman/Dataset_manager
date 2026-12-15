#!/usr/bin/env bash
set -euo pipefail
root="$(cd -- "$(dirname -- "$0")/.." && pwd)"
exec py -3.12 "$root/scripts/run_local_distribution.py" "$@"
