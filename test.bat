@echo off
rem Tum otomatik testleri calistirir; rapor reports\ klasorune yazilir.
cd /d "%~dp0"
set PYTHONUTF8=1
".venv\Scripts\python.exe" scripts\run_tests.py
pause
