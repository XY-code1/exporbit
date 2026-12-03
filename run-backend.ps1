# Backend server (uvicorn on :8010). Launched by start.ps1.
Set-Location (Join-Path $PSScriptRoot 'backend')
& ".\.venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8010
