@echo off
rem Double-click entry point: make sure the service is up, then open the UI.
rem Everything here is ASCII on purpose (see docs section 10).
setlocal
cd /d "%~dp0"
set URL=http://127.0.0.1:8000

rem Is it already answering?
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "try { $null = Invoke-WebRequest -UseBasicParsing -TimeoutSec 3 '%URL%/health'; exit 0 } catch { exit 1 }"
if errorlevel 1 (
  echo Starting the service in the background...
  wscript.exe "%~dp0scripts\start-service.vbs"
)

rem First start has to load 3 GB of weights; wait for the port, up to 120 s.
echo Waiting for http://127.0.0.1:8000 ...
set /a tries=0
:wait
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "try { $null = Invoke-WebRequest -UseBasicParsing -TimeoutSec 3 '%URL%/health'; exit 0 } catch { exit 1 }"
if not errorlevel 1 goto ready
set /a tries+=1
if %tries% geq 60 goto timeout
ping -n 3 127.0.0.1 >nul
goto wait

:ready
echo Service is up. Opening the UI.
start "" "%URL%/ui/"
ping -n 2 127.0.0.1 >nul
exit /b 0

:timeout
echo.
echo The service did not answer within 120 s.
echo Check server.err.log in the project folder for the reason.
pause
exit /b 1
