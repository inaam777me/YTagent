#!/usr/bin/env bash
# =============================================================================
# AI Shorts Factory — Ubuntu-only installer
# Supported: Ubuntu 22.04 LTS, Ubuntu 24.04 LTS
#
# Usage on your Ubuntu VPS:
#   cd /opt/ai-shorts-factory
#   sudo chmod +x deploy/ubuntu/*.sh
#   sudo bash deploy/ubuntu/install.sh
# =============================================================================
set -euo pipefail

INSTALL_DIR="${INSTALL_DIR:-/opt/ai-shorts-factory}"
APP_USER="${APP_USER:-shorts}"
PYTHON_BIN=""

require_ubuntu() {
  if [[ ! -f /etc/os-release ]]; then
    echo "ERROR: Cannot detect OS. This installer is for Ubuntu only." >&2
    exit 1
  fi
  # shellcheck source=/dev/null
  source /etc/os-release
  if [[ "${ID}" != "ubuntu" ]]; then
    echo "ERROR: This project runs on Ubuntu only. Detected: ${ID:-unknown}" >&2
    echo "       Use Ubuntu 22.04 or 24.04 on your VPS." >&2
    exit 1
  fi
  echo "==> Ubuntu ${VERSION_ID} (${VERSION_CODENAME})"
  case "${VERSION_ID}" in
    22.04|24.04) ;;
    *)
      echo "WARN: Untested Ubuntu version ${VERSION_ID}. Supported: 22.04, 24.04" >&2
      ;;
  esac
}

install_python312() {
  export DEBIAN_FRONTEND=noninteractive
  # shellcheck source=/dev/null
  source /etc/os-release

  if command -v python3.12 &>/dev/null; then
    PYTHON_BIN="python3.12"
    echo "==> Python 3.12 already installed"
    return
  fi

  echo "==> Installing Python 3.12..."
  apt-get update -qq
  apt-get install -y -qq software-properties-common curl ca-certificates

  if [[ "${VERSION_ID}" == "22.04" ]]; then
    add-apt-repository -y ppa:deadsnakes/ppa
    apt-get update -qq
  fi

  apt-get install -y -qq \
    python3.12 python3.12-venv python3.12-dev
  PYTHON_BIN="python3.12"
}

install_ngrok() {
  if command -v ngrok &>/dev/null; then
    echo "==> ngrok already installed"
    return
  fi
  echo "==> Installing ngrok..."
  curl -fsSL https://ngrok-agent.s3.amazonaws.com/ngrok.asc \
    | tee /etc/apt/trusted.gpg.d/ngrok.asc >/dev/null
  echo "deb https://ngrok-agent.s3.amazonaws.com buster main" \
    | tee /etc/apt/sources.list.d/ngrok.list >/dev/null
  apt-get update -qq
  apt-get install -y -qq ngrok
}

require_ubuntu

if [[ "${EUID}" -ne 0 ]]; then
  echo "ERROR: Run as root or with sudo on Ubuntu." >&2
  exit 1
fi

echo "==> AI Shorts Factory — Ubuntu installer"
echo "    Install dir: ${INSTALL_DIR}"
echo "    App user:    ${APP_USER}"

export DEBIAN_FRONTEND=noninteractive

install_python312

echo "==> Installing system packages..."
apt-get update -qq
apt-get install -y -qq \
  git rsync ffmpeg sqlite3 build-essential

install_ngrok

echo "==> Creating app user..."
if ! id "${APP_USER}" &>/dev/null; then
  useradd --system --home "${INSTALL_DIR}" --shell /usr/sbin/nologin "${APP_USER}"
fi

mkdir -p "${INSTALL_DIR}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"

if [[ -f "${PROJECT_ROOT}/main.py" ]]; then
  echo "==> Copying project to ${INSTALL_DIR}..."
  rsync -a --delete \
    --exclude '.venv' --exclude '__pycache__' --exclude 'output/*' \
    --exclude 'temp/*' --exclude 'logs/*.log' --exclude 'data/*.db' \
    --exclude '.env' \
    "${PROJECT_ROOT}/" "${INSTALL_DIR}/"
fi

if [[ ! -f "${INSTALL_DIR}/main.py" ]]; then
  echo "ERROR: main.py not found in ${INSTALL_DIR}. Copy the project first." >&2
  exit 1
fi

echo "==> Python virtual environment..."
sudo -u "${APP_USER}" "${PYTHON_BIN}" -m venv "${INSTALL_DIR}/.venv"
sudo -u "${APP_USER}" "${INSTALL_DIR}/.venv/bin/pip" install --upgrade pip -q
sudo -u "${APP_USER}" "${INSTALL_DIR}/.venv/bin/pip" install -r "${INSTALL_DIR}/requirements.txt" -q

if [[ ! -f "${INSTALL_DIR}/.env" ]]; then
  cp "${INSTALL_DIR}/deploy/ubuntu/env.production.example" "${INSTALL_DIR}/.env"
  echo "==> Created ${INSTALL_DIR}/.env"
fi

for dir in output temp logs data assets/music credentials; do
  mkdir -p "${INSTALL_DIR}/${dir}"
done

if [[ ! -f "${INSTALL_DIR}/deploy/ubuntu/ngrok.yml" ]]; then
  cp "${INSTALL_DIR}/deploy/ubuntu/ngrok.yml.example" "${INSTALL_DIR}/deploy/ubuntu/ngrok.yml"
  chmod 600 "${INSTALL_DIR}/deploy/ubuntu/ngrok.yml"
fi

chown -R "${APP_USER}:${APP_USER}" "${INSTALL_DIR}"

echo ""
echo "=============================================="
echo " Ubuntu install complete"
echo "=============================================="
echo ""
echo " Next:"
echo "   1. sudo nano ${INSTALL_DIR}/deploy/ubuntu/ngrok.yml   # add ngrok authtoken"
echo "   2. sudo nano ${INSTALL_DIR}/.env"
echo "   3. sudo bash ${INSTALL_DIR}/deploy/ubuntu/setup-systemd.sh"
echo "   4. sudo bash ${INSTALL_DIR}/deploy/ubuntu/start.sh"
echo ""
