@echo off
rem Veritabani ve belgelerin yedegini alir (yedekler\ klasorune).
cd /d "%~dp0"
set PYTHONUTF8=1
".venv\Scripts\python.exe" manage.py backup
pause
