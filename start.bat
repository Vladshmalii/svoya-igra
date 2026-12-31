@echo off
cd /d "%~dp0"
set HOST=0.0.0.0
set PORT=7777

if exist .env (
  for /f "usebackq tokens=1,* delims==" %%a in (".env") do (
    if not "%%a"=="" (
      set "var_name=%%a"
      if not "!var_name:~0,1!"=="#" (
        set "%%a=%%b"
      )
    )
  )
)

start "" http://localhost:%PORT%
python -m uvicorn server:app --host %HOST% --port %PORT%
pause
