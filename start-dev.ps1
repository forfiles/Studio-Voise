$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host "=== VoxForge AI — Starting Local Self-Hosted Platform ===" -ForegroundColor Black -BackgroundColor White

# Start FastAPI backend
Start-Process powershell -ArgumentList @(
  "-NoExit",
  "-Command",
  "Set-Location '$root\backend'; & '.\.venv\Scripts\python.exe' -m uvicorn app.main:app --host 127.0.0.1 --port 8000"
)

Start-Sleep -Seconds 2

# Start Vite frontend
Start-Process powershell -ArgumentList @(
  "-NoExit",
  "-Command",
  "Set-Location '$root\frontend'; npm run dev"
)

Write-Host ""
Write-Host "Backend API : http://127.0.0.1:8000/docs"
Write-Host "Web App     : http://localhost:5173"
Write-Host ""
Write-Host "All AI inference runs 100% locally. No external commercial APIs are used."
