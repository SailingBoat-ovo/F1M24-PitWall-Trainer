@echo off
chcp 65001 >nul
setlocal
title F1 Manager 2024 Pit-Wall Trainer
cd /d "%~dp0"

set "PY_CMD="
where python >nul 2>nul
if %ERRORLEVEL%==0 (
    set "PY_CMD=python"
) else (
    where py >nul 2>nul
    if %ERRORLEVEL%==0 (
        set "PY_CMD=py -3"
    )
)

if "%PY_CMD%"=="" (
    echo [ERROR] Python 3.9+ was not found in PATH.
    echo [ERROR] Please install Python 3 from https://www.python.org/ and check "Add Python to PATH".
    echo.
    pause
    exit /b 1
)

%PY_CMD% "%~dp0launcher_tui.py" %*
if errorlevel 1 (
    echo.
    echo [ERROR] Launcher exited with error code %ERRORLEVEL%.
    pause
    exit /b %ERRORLEVEL%
)
exit /b 0
