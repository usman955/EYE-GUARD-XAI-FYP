@echo off
cd /d "%~dp0backend"
python public.py %*
pause
