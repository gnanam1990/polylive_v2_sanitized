@echo off
title Polymarket Reactor Bot
echo ===================================================
echo   Polymarket Reactor Bot - Multi-Process System
echo ===================================================
echo.
echo Starting Reactor...
echo.

cd /d "%~dp0"

REM Check if virtual environment exists (optional)
if exist .venv\Scripts\activate.bat (
    call .venv\Scripts\activate.bat
)

python backend/main_reactor.py

echo.
echo Bot Stopped.
pause
