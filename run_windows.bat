@echo off
setlocal
cd /d "%~dp0"

set "PYTHON_CMD=py -3"
where py >nul 2>&1
if errorlevel 1 set "PYTHON_CMD=python"

%PYTHON_CMD% -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>&1
if errorlevel 1 (
    echo Python 3.11 or newer is required. Install Python 3.11 and try again.
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    %PYTHON_CMD% -m venv .venv
    if errorlevel 1 goto :failed
)

".venv\Scripts\python.exe" -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)"
if errorlevel 1 (
    echo The existing .venv uses Python older than 3.11. Remove .venv and run this file again.
    pause
    exit /b 1
)

".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto :failed

".venv\Scripts\python.exe" database\seed.py
if errorlevel 1 goto :failed

if not defined PORT set "PORT=8501"
".venv\Scripts\python.exe" -m streamlit run app.py --server.port %PORT% --server.headless=false
exit /b %errorlevel%

:failed
echo Setup failed. Check the message above, then run this file again.
pause
exit /b 1
