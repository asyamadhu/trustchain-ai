#!/usr/bin/env bash
# Start the API and dashboard on http://localhost:8000
set -euo pipefail
cd "$(dirname "$0")/.."
exec .venv/bin/python -m uvicorn trustchain.api.app:app --host 0.0.0.0 --port 8000 --reload
