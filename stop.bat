@echo off
title DevForge AI - Stopper
cls
echo ======================================================================
echo   Stopping DevForge AI servers...
echo ======================================================================

echo Stopping Backend on port 8000...
for /f "tokens=5" %%a in ('netstat -aon ^| findstr :8000 ^| findstr LISTENING') do (
    taskkill /F /PID %%a >nul 2>&1
)

echo Stopping Frontend on port 5173...
for /f "tokens=5" %%a in ('netstat -aon ^| findstr :5173 ^| findstr LISTENING') do (
    taskkill /F /PID %%a >nul 2>&1
)

echo.
echo All DevForge AI services have been stopped.
echo ======================================================================
timeout /t 3 >nul
