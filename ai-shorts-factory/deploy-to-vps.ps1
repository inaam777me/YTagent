# Upload project to Ubuntu VPS and run installer
# Usage: powershell -ExecutionPolicy Bypass -File deploy-to-vps.ps1

$ErrorActionPreference = "Stop"
$ProjectRoot = $PSScriptRoot
$EnvFile = Join-Path $ProjectRoot "deploy\ubuntu\vps.env"

if (-not (Test-Path $EnvFile)) {
    Write-Host "Missing deploy/ubuntu/vps.env" -ForegroundColor Red
    exit 1
}

Get-Content $EnvFile | ForEach-Object {
    if ($_ -match '^\s*([^#][^=]+)=(.*)$') {
        Set-Variable -Name $matches[1].Trim() -Value $matches[2].Trim() -Scope Script
    }
}

if (-not (Test-Path $VPS_KEY)) {
    Write-Host "SSH key not found: $VPS_KEY" -ForegroundColor Red
    exit 1
}

$SshArgs = @("-i", $VPS_KEY, "-o", "StrictHostKeyChecking=accept-new")
$Remote = "${VPS_USER}@${VPS_HOST}"

Write-Host "==> Creating install dir on VPS..." -ForegroundColor Cyan
ssh @SshArgs $Remote "sudo mkdir -p $VPS_INSTALL_DIR && sudo chown ubuntu:ubuntu $VPS_INSTALL_DIR"

Write-Host "==> Uploading project (may take a minute)..." -ForegroundColor Cyan
scp @SshArgs -r `
    "$ProjectRoot\app" `
    "$ProjectRoot\assets" `
    "$ProjectRoot\deploy" `
    "$ProjectRoot\main.py" `
    "$ProjectRoot\requirements.txt" `
    "$ProjectRoot\.env.example" `
    "${Remote}:${VPS_INSTALL_DIR}/"

Write-Host "==> Running Ubuntu installer on VPS..." -ForegroundColor Cyan
ssh @SshArgs $Remote @"
cd $VPS_INSTALL_DIR && \
sudo chmod +x deploy/ubuntu/*.sh && \
sudo bash deploy/ubuntu/install.sh
"@

Write-Host ""
Write-Host "============================================" -ForegroundColor Green
Write-Host " Upload + install done." -ForegroundColor Green
Write-Host "============================================" -ForegroundColor Green
Write-Host ""
Write-Host "Next on VPS (SSH in first):" -ForegroundColor Yellow
Write-Host "  1. sudo nano $VPS_INSTALL_DIR/deploy/ubuntu/ngrok.yml"
Write-Host "  2. sudo nano $VPS_INSTALL_DIR/.env"
Write-Host "  3. sudo bash $VPS_INSTALL_DIR/deploy/ubuntu/setup-systemd.sh"
Write-Host "  4. sudo bash $VPS_INSTALL_DIR/deploy/ubuntu/start.sh"
Write-Host "  5. sudo bash $VPS_INSTALL_DIR/deploy/ubuntu/status.sh"
Write-Host ""
Write-Host "Or run: powershell -File ssh-connect.ps1" -ForegroundColor Cyan
