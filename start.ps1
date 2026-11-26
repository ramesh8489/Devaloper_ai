# DevForge AI One-Click PowerShell Launcher
Set-Location -Path $PSScriptRoot

Write-Host "======================================================================" -ForegroundColor Cyan
Write-Host "  DEVFORGE AI — ONE-CLICK RUNNER" -ForegroundColor Green
Write-Host "  Describe Your Idea. AI Builds Your Software." -ForegroundColor Gray
Write-Host "======================================================================" -ForegroundColor Cyan
Write-Host ""

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Error "Virtual environment not found at .venv! Run: python -m venv .venv"
    exit 1
}

if (-not (Test-Path "backend\.env")) {
    Write-Host "[INFO] Creating backend\.env from template..." -ForegroundColor Yellow
    Copy-Item "backend\.env.example" "backend\.env"
}

Write-Host "[1/3] Checking database migrations..." -ForegroundColor Yellow
& ".\.venv\Scripts\python.exe" backend\manage.py migrate --noinput | Out-Null

Write-Host "[2/3] Launching Backend & Frontend services..." -ForegroundColor Yellow

# Start backend in a separate window
Start-Process -FilePath "cmd.exe" -ArgumentList "/k cd /d `"$PSScriptRoot\backend`" && `"$PSScriptRoot\.venv\Scripts\python.exe`" manage.py runserver 127.0.0.1:8000"

# Start frontend in a separate window
Start-Process -FilePath "cmd.exe" -ArgumentList "/k cd /d `"$PSScriptRoot\frontend`" && npm run dev"

Write-Host "[3/3] Opening browser at http://localhost:5173..." -ForegroundColor Green
Start-Sleep -Seconds 4
Start-Process "http://localhost:5173"

Write-Host ""
Write-Host "======================================================================" -ForegroundColor Cyan
Write-Host "  DevForge AI is now RUNNING!" -ForegroundColor Green
Write-Host "  Frontend IDE: http://localhost:5173" -ForegroundColor White
Write-Host "  Backend API:  http://127.0.0.1:8000" -ForegroundColor White
Write-Host "  To stop: Run .\stop.bat or close the open command windows." -ForegroundColor Gray
Write-Host "======================================================================" -ForegroundColor Cyan
