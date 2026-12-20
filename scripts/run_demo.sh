#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT}"
export DEMO_MODE=1
PYTHON="${ROOT}/.venv/bin/python"
if [[ ! -x "${PYTHON}" ]]; then
  PYTHON="python3"
fi
exec "${PYTHON}" -m pooplesos --demo --host 0.0.0.0 --port "${POOPLES_PORT:-8080}"
