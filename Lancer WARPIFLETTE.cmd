@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" "%~dp0warpiflette.py" %*
) else (
  python "%~dp0warpiflette.py" %*
)
if errorlevel 1 pause
