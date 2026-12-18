@echo off
title Vedanti AI Teacher - Local Backend
cd /d "%~dp0backend"
echo Starting Vedanti Backend on http://127.0.0.1:8000 ...
echo Keep this window open while testing!
echo.
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --ws-ping-interval 30 --ws-ping-timeout 30
pause
