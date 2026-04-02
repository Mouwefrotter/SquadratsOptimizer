@echo off
setlocal
cd /d "%~dp0"
echo Starting OSRM container...
docker-compose up -d osrm
if errorlevel 1 (
  echo.
  echo Failed to start OSRM. Check Docker Desktop is running.
  pause
  exit /b 1
)
echo.
echo OSRM started. Wait ~30 seconds before running optimizer.
pause
