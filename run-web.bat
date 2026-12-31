@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo [!] شغّل install.bat أول مرة.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" app_web.py
