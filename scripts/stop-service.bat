@echo off
rem Double-click to stop this project's translation service only.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0stop-service.ps1"
ping -n 3 127.0.0.1 >nul
