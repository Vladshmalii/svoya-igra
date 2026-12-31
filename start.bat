@echo off
cd /d "%~dp0"
start "" http://localhost:7777
python -m uvicorn server:app --host 0.0.0.0 --port 7777
pause
