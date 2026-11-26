@echo off
title DevForge AI - Launcher
cls
echo ======================================================================
echo   DEVFORGE AI — ONE-CLICK RUNNER
echo   Describe Your Idea. AI Builds Your Software.
echo ======================================================================
echo.

cd /d "%~dp0"

echo [1/3] Checking environment...
if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] Virtual environment not found at .venv!
    echo Please create it with: python -m venv .venv
    pause
    exit /b 1
)

if not exist "backend\.env" (
    echo [INFO] Creating backend\.env from template...
    copy backend\.env.example backend\.env >nul
)

echo [2/3] Verifying database migrations...
.venv\Scripts\python.exe backend\manage.py migrate --noinput >nul 2>&1

echo [3/3] Starting DevForge AI Servers...
echo.
echo   - Backend Server:  http://127.0.0.1:8000
echo   - Frontend IDE:    http://localhost:5173
echo.
echo Launching Backend (Django ASGI) in a new window...
start "DevForge AI - Backend (Django)" cmd /k "cd /d ""%~dp0backend"" && ""%~dp0.venv\Scripts\python.exe"" manage.py runserver 127.0.0.1:8000"

echo Launching Frontend (Vite + React) in a new window...
start "DevForge AI - Frontend (Vite)" cmd /k "cd /d ""%~dp0frontend"" && npm run dev"

echo Waiting 4 seconds for servers to initialize...
timeout /t 4 /nobreak >nul

echo Opening browser at http://localhost:5173...
start http://localhost:5173

echo.
echo ======================================================================
echo   DevForge AI is now RUNNING!
echo   Frontend: http://localhost:5173
echo   Backend:  http://127.0.0.1:8000
echo.
echo   Press any key to close this launcher (servers will keep running).
echo   To stop DevForge AI, run stop.bat or close the server command windows.
echo ======================================================================
pause >nul
