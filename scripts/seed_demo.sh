#!/usr/bin/env bash
# Load the centrepiece scenario into a running server (start it first: make run)
set -euo pipefail
SCENARIO="${1:-centrepiece}"
N="${2:-1500}"
curl -fsS -X POST "http://localhost:8000/api/demo/load?scenario=${SCENARIO}&n=${N}"
echo
