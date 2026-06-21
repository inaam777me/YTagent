#!/usr/bin/env bash
# Enable systemd services on Ubuntu (auto-start on boot)
set -euo pipefail

INSTALL_DIR="${INSTALL_DIR:-/home/ubuntu/YTagent/ai-shorts-factory}"
APP_USER="${APP_USER:-ubuntu}"

if [[ -f /etc/os-release ]]; then
  # shellcheck source=/dev/null
  source /etc/os-release
  if [[ "${ID}" != "ubuntu" ]]; then
    echo "ERROR: Ubuntu only. Detected: ${ID}" >&2
    exit 1
  fi
fi

if [[ "${EUID}" -ne 0 ]]; then
  echo "ERROR: Run with sudo on Ubuntu." >&2
  exit 1
fi

sed "s|@INSTALL_DIR@|${INSTALL_DIR}|g; s|@APP_USER@|${APP_USER}|g" \
  "${INSTALL_DIR}/deploy/ubuntu/ai-shorts-factory.service" \
  > /etc/systemd/system/ai-shorts-factory.service

sed "s|@INSTALL_DIR@|${INSTALL_DIR}|g; s|@APP_USER@|${APP_USER}|g" \
  "${INSTALL_DIR}/deploy/ubuntu/ngrok-shortsfactory.service" \
  > /etc/systemd/system/ngrok-shortsfactory.service

systemctl daemon-reload
systemctl enable ai-shorts-factory.service ngrok-shortsfactory.service

echo "Ubuntu systemd services enabled (start on boot)."
