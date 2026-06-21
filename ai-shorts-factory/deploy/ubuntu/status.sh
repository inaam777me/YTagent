#!/usr/bin/env bash
set -euo pipefail

INSTALL_DIR="${INSTALL_DIR:-/opt/ai-shorts-factory}"
NGROK_API="${NGROK_API_URL:-http://127.0.0.1:4040}"

if [[ -f /etc/os-release ]]; then
  # shellcheck source=/dev/null
  source /etc/os-release
  echo "========== AI Shorts Factory — Ubuntu ${VERSION_ID:-?} =========="
else
  echo "========== AI Shorts Factory — Status =========="
fi
echo ""

for svc in ai-shorts-factory ngrok-shortsfactory; do
  if systemctl is-active --quiet "$svc" 2>/dev/null; then
    echo "  ✓ $svc running"
  else
    echo "  ✗ $svc not running"
  fi
done
echo ""

if curl -sf "http://127.0.0.1:8000/health" >/dev/null 2>&1; then
  echo "  ✓ App OK on http://127.0.0.1:8000"
else
  echo "  ✗ App not responding"
fi
echo ""

echo "--- Public watch link (ngrok) ---"
PUBLIC_URL=""
if curl -sf "${NGROK_API}/api/tunnels" 2>/dev/null | grep -q public_url; then
  PUBLIC_URL=$(curl -sf "${NGROK_API}/api/tunnels" | python3 -c "
import sys, json
for t in json.load(sys.stdin).get('tunnels', []):
    u = t.get('public_url', '')
    if u.startswith('https'):
        print(u); break
" 2>/dev/null || true)
fi

if [[ -n "$PUBLIC_URL" ]]; then
  echo "  Dashboard: ${PUBLIC_URL}/dashboard"
  echo "  Add to .env: PUBLIC_URL=${PUBLIC_URL}"
else
  echo "  (start ngrok: sudo systemctl start ngrok-shortsfactory)"
fi
echo ""
