@echo off
rem DYS kurulumu. Demo verisi icin:  kur.bat -Demo
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\kur.ps1" %*
pause
