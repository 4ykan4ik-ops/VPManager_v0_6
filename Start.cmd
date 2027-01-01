@echo off
cd /d "%~dp0"
if exist "%LOCALAPPDATA%\Programs\Python\Python313\python.exe" (
  "%LOCALAPPDATA%\Programs\Python\Python313\python.exe" -B app.py %*
) else (
  python -B app.py %*
)
if errorlevel 1 pause
