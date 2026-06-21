#!/usr/bin/env bash
set -euo pipefail
sudo systemctl start ai-shorts-factory
sleep 2
sudo systemctl start ngrok-shortsfactory
sleep 2
bash "$(dirname "$0")/status.sh"
