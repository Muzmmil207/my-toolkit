@echo off
setlocal
title my-toolkit
cd /d "%~dp0"

rem already running: just open the browser
powershell -NoProfile -Command "try{$c=New-Object Net.Sockets.TcpClient;$c.Connect('127.0.0.1',8000);exit 0}catch{exit 1}" >nul 2>&1
if not errorlevel 1 (
  start "" http://127.0.0.1:8000
  exit /b 0
)

rem open the browser once the server has had a moment to start
start "" powershell -NoProfile -WindowStyle Hidden -Command "Start-Sleep -Milliseconds 2000; Start-Process 'http://127.0.0.1:8000'"

uv run python manage.py runserver 127.0.0.1:8000
