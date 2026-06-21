# SSH into your Ubuntu VPS
# Usage: powershell -ExecutionPolicy Bypass -File ssh-connect.ps1

$ErrorActionPreference = "Stop"
$ProjectRoot = $PSScriptRoot
$EnvFile = Join-Path $ProjectRoot "deploy\ubuntu\vps.env"

if (-not (Test-Path $EnvFile)) {
    Write-Host "Missing deploy/ubuntu/vps.env — copy from vps.env.example" -ForegroundColor Red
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

Write-Host "Connecting to $VPS_USER@$VPS_HOST ..." -ForegroundColor Cyan
ssh -i "$VPS_KEY" "${VPS_USER}@${VPS_HOST}"
