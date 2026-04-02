@echo off
setlocal
cd /d "%~dp0"
echo Running optimizer with default home/start/finish...
docker-compose run --rm squadrat-app
if errorlevel 1 (
  echo.
  echo Optimizer failed. Make sure OSRM is running first (start_osrm.bat).
  pause
  exit /b 1
)
echo.
echo Done. Check my_data\squadrat_optimal_route.gpx
pause
