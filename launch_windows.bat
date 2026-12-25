@echo off
title AI Video Automation Desktop Studio
echo Starting Local Video Automation Studio on http://127.0.0.1:8765 ...
start "" /B python gui\server.py
timeout /t 2 /nobreak >nul
where msedge >nul 2>&1
if %ERRORLEVEL%==0 (
  start "" msedge --app=http://127.0.0.1:8765
) else (
  start "" chrome --app=http://127.0.0.1:8765
)
