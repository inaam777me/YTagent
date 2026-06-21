#!/usr/bin/env bash
# =============================================================================
# One command to run on Ubuntu VPS after you copy the project to /opt
#
#   cd /opt/ai-shorts-factory
#   sudo chmod +x deploy/ubuntu/*.sh
#   sudo bash deploy/ubuntu/run.sh
#
# Before start: edit deploy/ubuntu/ngrok.yml (authtoken) and .env
# =============================================================================
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "${DIR}/../.." && pwd)"

if [[ -f /etc/os-release ]]; then
  # shellcheck source=/dev/null
  source /etc/os-release
  if [[ "${ID}" != "ubuntu" ]]; then
    echo "ERROR: This script is for Ubuntu only." >&2
    exit 1
  fi
fi

cd "${ROOT}"
bash "${DIR}/install.sh"
bash "${DIR}/setup-systemd.sh"

echo ""
echo "Configure before starting:"
echo "  sudo nano ${ROOT}/deploy/ubuntu/ngrok.yml"
echo "  sudo nano ${ROOT}/.env"
echo ""

if [[ "${SKIP_PROMPT:-}" != "1" ]]; then
  read -r -p "Press Enter after you saved ngrok.yml and .env..." _
fi

bash "${DIR}/start.sh"
