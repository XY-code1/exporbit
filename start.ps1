# Exporbit local launcher (Windows PowerShell)
# Usage:  .\start.ps1
$ErrorActionPreference = 'Continue'
$root = $PSScriptRoot
Set-Location $root

function Fail($msg) {
    Write-Host ""
    Write-Host $msg -ForegroundColor Red
    exit 1
}

Write-Host "[0/4] Checking Docker engine..." -ForegroundColor Cyan
docker info 2>&1 | Out-Null
if ($LASTEXITCODE -ne 0) {
    Fail "Docker engine is NOT running.`nStart Docker Desktop, wait until it says running, then re-run:  .\start.ps1"
}

Write-Host "[1/4] Starting PostgreSQL..." -ForegroundColor Cyan
docker compose up -d postgres 2>&1 | Out-Null
if ($LASTEXITCODE -ne 0) { Fail "docker compose up failed. Run 'docker compose up -d postgres' manually to see why." }
$cid = (docker compose ps -q postgres 2>$null)
if (-not $cid) { Fail "postgres container did not start." }
Write-Host "      Waiting for the database to become healthy..."
for ($i = 0; $i -lt 60; $i++) {
    $status = (docker inspect --format '{{.State.Health.Status}}' $cid 2>$null)
    if ($status -eq 'healthy') { break }
    Start-Sleep -Seconds 2
}
docker compose ps

Write-Host "[2/4] Backend dependencies..." -ForegroundColor Cyan
if (-not (Test-Path "$root\backend\.venv\Scripts\python.exe")) {
    Set-Location "$root\backend"
    python -m venv .venv
    .\.venv\Scripts\pip.exe install --upgrade pip 2>&1 | Out-Null
    .\.venv\Scripts\pip.exe install -r requirements.txt 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0) { Fail "pip install failed." }
} else {
    Write-Host "      .venv already present, skipping install."
}

Write-Host "[3/4] Applying migrations..." -ForegroundColor Cyan
Set-Location "$root\backend"
.\.venv\Scripts\python.exe -m alembic upgrade head
if ($LASTEXITCODE -ne 0) { Fail "Migration failed. Check the output above." }
.\.venv\Scripts\python.exe -m alembic current

Write-Host "[4/4] Starting services..." -ForegroundColor Cyan
if (-not (Test-Path "$root\prototype\node_modules")) {
    Set-Location "$root\prototype"
    npm ci
    if ($LASTEXITCODE -ne 0) { Fail "npm ci failed." }
}
Start-Process powershell "-NoExit -File `"$root\run-backend.ps1`""
Start-Sleep -Seconds 2
Start-Process powershell "-NoExit -File `"$root\run-frontend.ps1`""

Write-Host ""
Write-Host "Backend  : http://127.0.0.1:8010/health" -ForegroundColor Green
Write-Host "Frontend : http://localhost:5173" -ForegroundColor Green
Write-Host "(two new windows opened for backend / frontend logs)" -ForegroundColor Gray
