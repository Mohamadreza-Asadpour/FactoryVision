# FactoryVision AI - Windows development launcher (PowerShell)
# Usage: .\scripts\dev.ps1
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")

Write-Host "[factoryvision] starting backend on :8000"
Start-Process -NoNewWindow python -ArgumentList "-m", "uvicorn", "backend.app.main:app", "--host", "127.0.0.1", "--port", "8000"

Write-Host "[factoryvision] starting frontend on :3000"
Push-Location frontend
if (-not (Test-Path node_modules)) { npm install }
npm run dev
Pop-Location
