@echo off
set PYTHONIOENCODING=utf-8
cd /d "%~dp0"
C:\py\python.exe -X utf8 server\app.py %*
pause
