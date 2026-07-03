@echo off
setlocal enabledelayedexpansion

if /I "%~1"=="electron" goto :electron
if /I "%~1"=="-electron" goto :electron

:: Default: launch web dev mode
echo ===================================
echo    Starting Jarvis AI Assistant
echo    Backend:  http://localhost:7777
echo    Frontend: http://localhost:3000
echo ===================================
cd /d "%~dp0"
call venv\Scripts\activate
jarvis --dev
goto :end

:electron
:: Launch in desktop mode (Electron wrapper)
echo ===================================
echo    Starting Jarvis Desktop
echo ===================================
cd /d "%~dp0"

:: Check if Electron is installed
if not exist "electron\node_modules" (
    echo [Jarvis] Installing Electron dependencies...
    cd electron
    call npm install
    cd ..
)

:: Check if React is built
if not exist "web\dist" (
    echo [Jarvis] Building React frontend...
    cd web
    call npm install
    call npm run build
    cd ..
)

:: Launch Electron
echo [Jarvis] Starting desktop app...
cd electron
call npx electron .
cd ..

:end
pause
