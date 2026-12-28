@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (set "REPAIR_PY=python") else (set "REPAIR_PY=py -3")
%REPAIR_PY% -c "import sys;sys.exit(sys.version_info < (3,10))"
if errorlevel 1 (
    echo Install Python 3.10 or newer, then start this file again.
    pause
    exit /b 1
)
%REPAIR_PY% -c "import serial,docx" >nul 2>nul
if errorlevel 1 (
    echo Setting up optional packages for USB and existing dashboard exports...
    %REPAIR_PY% -m pip --disable-pip-version-check install --retries 1 --timeout 8 -r requirements.txt
    if errorlevel 1 echo Optional packages unavailable. Continuing with the simulator.
)
%REPAIR_PY% start_platform.py
if errorlevel 1 pause

