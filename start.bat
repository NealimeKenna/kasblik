@echo off
setlocal
cd /d "%~dp0"
set PORT=8770
set URL=http://localhost:%PORT%/
echo finance-forecast on Windows is in beta and untested. Please report anything that doesn't work.

where py >nul 2>nul && (set PYTHON=py -3) || (set PYTHON=python)
%PYTHON% -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>nul
if errorlevel 1 (
    echo finance-forecast needs Python 3.11 or newer. Install it from python.org ^(tick "Add python.exe to PATH"^), then start again.
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo First start: preparing everything, this takes a minute...
    %PYTHON% -m venv .venv
    if errorlevel 1 (
        echo Couldn't create the Python environment.
        pause
        exit /b 1
    )
)

fc /b requirements.txt .venv\installed-requirements.txt >nul 2>nul
if errorlevel 1 (
    ".venv\Scripts\python.exe" -m pip install --quiet --disable-pip-version-check -r requirements.txt
    if errorlevel 1 (
        pause
        exit /b 1
    )
    copy /y requirements.txt .venv\installed-requirements.txt >nul
)

".venv\Scripts\python.exe" -c "import socket, sys; sys.exit(socket.socket().connect_ex(('127.0.0.1', %PORT%)) != 0)"
if not errorlevel 1 (
    echo The dashboard is already running, opening %URL%
    start "" "%URL%"
    exit /b 0
)

echo Starting the dashboard on %URL% (close this window to stop it)
".venv\Scripts\python.exe" finance-forecast dashboard %PORT%
