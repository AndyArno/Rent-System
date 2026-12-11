@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0..\frontend"
echo [1/2] Installing/checking frontend dependencies...
if not exist node_modules (
    call npm install
    if errorlevel 1 exit /b 1
)
echo [2/2] Building frontend into backend\app\static ...
call npm run build
if errorlevel 1 exit /b 1
echo Build completed: backend\app\static
endlocal
