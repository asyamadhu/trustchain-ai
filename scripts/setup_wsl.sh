#!/usr/bin/env bash
# One-time setup on Ubuntu under WSL2. Run from the project root.
set -euo pipefail
cd "$(dirname "$0")/.."
case "$PWD" in
  /mnt/*) echo "Keep the project on the Linux filesystem, not under /mnt/c." >&2; exit 1 ;;
esac
sudo apt update
sudo apt install -y python3 python3-venv python3-pip build-essential libgomp1 git make sqlite3
git config --global core.autocrlf input
make setup
echo "Done. Next: make test"
