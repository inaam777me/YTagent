#!/usr/bin/env bash
# Quick fix for permission error — run on VPS from project folder:
#   cd /home/ubuntu/YTagent/ai-shorts-factory
#   sudo bash deploy/ubuntu/fix-permissions.sh
#   sudo bash deploy/ubuntu/install.sh
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
USER="${SUDO_USER:-ubuntu}"

echo "==> Fixing permissions in ${DIR} for user ${USER}..."

if [[ "${EUID}" -ne 0 ]]; then
  echo "Run with sudo" >&2
  exit 1
fi

chown -R "${USER}:${USER}" "${DIR}"

if [[ -d "${DIR}/.venv" ]]; then
  echo "==> Removing old .venv..."
  rm -rf "${DIR}/.venv"
fi

echo "==> Done. Now run: sudo bash deploy/ubuntu/install.sh"
