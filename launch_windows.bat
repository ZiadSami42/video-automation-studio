@echo off
setlocal enabledelayedexpansion
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
chcp 65001 >nul 2>&1
title AI Video Automation Desktop Studio

REM 1. Detect Python (python or py)
where python >nul 2>&1
if %ERRORLEVEL%==0 (
  set "PY_CMD=python"
) else (
  where py >nul 2>&1
  if %ERRORLEVEL%==0 (
    set "PY_CMD=py -3"
  ) else (
    echo [ERROR] Python 3.10+ not found in PATH. Please install Python from https://python.org
    pause
    exit /b 1
  )
)

REM 2. Check if port 8765 is already running; only launch server if not running
netstat -ano | findstr ":8765 " | findstr "LISTENING" >nul 2>&1
if %ERRORLEVEL%==0 (
  echo Studio server is already running on http://127.0.0.1:8765
) else (
  echo Starting Local Video Automation Studio on http://127.0.0.1:8765 ...
  start "" /B %PY_CMD% gui\server.py
  timeout /t 2 /nobreak >nul
)

REM 3. Open native app window using Edge, Chrome, or default browser fallback
set "URL=http://127.0.0.1:8765"
if exist "%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe" (
  start "" "%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe" --app=%URL%
) else if exist "%ProgramFiles%\Microsoft\Edge\Application\msedge.exe" (
  start "" "%ProgramFiles%\Microsoft\Edge\Application\msedge.exe" --app=%URL%
) else if exist "%ProgramFiles%\Google\Chrome\Application\chrome.exe" (
  start "" "%ProgramFiles%\Google\Chrome\Application\chrome.exe" --app=%URL%
) else if exist "%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe" (
  start "" "%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe" --app=%URL%
) else (
  start "" %URL%
)
endlocal
