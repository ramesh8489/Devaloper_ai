# DevForge AI Stopper for PowerShell
Write-Host "======================================================================" -ForegroundColor Cyan
Write-Host "  Stopping DevForge AI servers..." -ForegroundColor Yellow
Write-Host "======================================================================" -ForegroundColor Cyan

# Stop process listening on port 8000 (Backend)
$port8000 = Get-NetTCPConnection -LocalPort 8000 -ErrorAction SilentlyContinue | Select-Object -ExpandProperty OwningProcess -Unique
if ($port8000) {
    Write-Host "Stopping Backend (PID: $port8000)..." -ForegroundColor Gray
    Stop-Process -Id $port8000 -Force -ErrorAction SilentlyContinue
}

# Stop process listening on port 5173 (Frontend)
$port5173 = Get-NetTCPConnection -LocalPort 5173 -ErrorAction SilentlyContinue | Select-Object -ExpandProperty OwningProcess -Unique
if ($port5173) {
    Write-Host "Stopping Frontend (PID: $port5173)..." -ForegroundColor Gray
    Stop-Process -Id $port5173 -Force -ErrorAction SilentlyContinue
}

Write-Host "All DevForge AI services have been stopped." -ForegroundColor Green
Write-Host "======================================================================" -ForegroundColor Cyan
