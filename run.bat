@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Creating Python virtual environment...
    python -m venv .venv
    if errorlevel 1 exit /b 1
    echo Installing backend requirements...
    .venv\Scripts\pip.exe install -r backend\requirements.txt
    if errorlevel 1 exit /b 1
)

if not exist "config.yaml" (
    echo Copying config.example.yaml to config.yaml...
    copy /Y config.example.yaml config.yaml >nul
)

echo Running database migrations...
cd backend
..\.venv\Scripts\python.exe -m alembic upgrade head
if errorlevel 1 exit /b 1

echo Starting Rent Management Server at http://127.0.0.1:8080 ...
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8080 --workers 1
endlocal
