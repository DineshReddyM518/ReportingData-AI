@echo off
setlocal
cd /d "%~dp0.."

set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" (
    echo ERROR: Virtual environment not found. Run Setup_WhatsApp_Agent_Python.bat first.
    pause
    exit /b 1
)

echo [1/2] Previewing WhatsApp exports in 01_input\...
"%PY%" "05_agents\agent1_intake\agent1.py" --preview
if errorlevel 1 (
    echo ERROR: Preview failed.
    pause
    exit /b 1
)

echo.
choice /c YN /n /m "Import into local database (originals untouched)? [Y/N]: "
if errorlevel 2 (
    echo Cancelled.
    pause
    exit /b 0
)

echo.
echo [2/2] Importing WhatsApp data (Agent 1)...
"%PY%" "05_agents\agent1_intake\agent1.py"
if errorlevel 1 (
    echo ERROR: Agent 1 import failed. Check 08_logs\agent1.log.
    pause
    exit /b 1
)

echo.
pause
exit /b 0
