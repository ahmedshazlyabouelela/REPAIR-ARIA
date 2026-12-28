@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
    python aria_start.py --math
) else (
    py -3 aria_start.py --math
)
if errorlevel 1 pause
