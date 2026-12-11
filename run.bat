@echo off
REM One-click launcher for Windows: creates the virtual environment on first run.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Creating virtual environment...
    python -m venv .venv || goto :error
    ".venv\Scripts\python.exe" -m pip install --upgrade pip
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto :error
)
start "" ".venv\Scripts\pythonw.exe" main.py %*
exit /b 0

:error
echo.
echo Setup failed. Make sure Python 3.11+ is installed and on PATH.
pause
exit /b 1
