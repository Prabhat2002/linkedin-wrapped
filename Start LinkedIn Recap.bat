@echo off
rem Double-click to start LinkedIn Recap on this computer (opens http://localhost:8501).
rem First run installs everything (a few minutes). Needs Python 3.12 and Google Chrome.
title LinkedIn Recap
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0run_local.ps1"
echo.
echo LinkedIn Recap has stopped. Press any key to close this window.
pause >nul
