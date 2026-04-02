@echo off
setlocal
cd /d "%~dp0my_data"
echo Starting local web server for tile selector...
echo Open this in your browser:
echo http://localhost:8000/select_tiles_from_squadrats_map.html
echo.
echo Press Ctrl+C to stop the server.
python -m http.server 8000
