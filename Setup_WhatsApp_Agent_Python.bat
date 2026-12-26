@echo off
setlocal
title WhatsApp Agent System - Python Environment Setup

set "ROOT=%~dp0WhatsApp_3Agent_AI_System"
if not exist "%ROOT%" (
    echo ERROR: Project folder not found.
    echo Run Create_WhatsApp_Agent_Folders.bat first and keep this file beside it.
    pause
    exit /b 1
)

cd /d "%ROOT%"

echo Checking Python 3.12...
set "PY_CMD=py -3.12"
%PY_CMD% --version >nul 2>&1
if errorlevel 1 (
    set "PY_CMD=python"
    python --version >nul 2>&1
    if errorlevel 1 (
        echo.
        echo Python 3.12 was not found.
        echo Install Python 3.12 x64 from https://www.python.org/downloads/release/python-312/
        echo During setup, select "Add python.exe to PATH".
        pause
        exit /b 1
    )
)
%PY_CMD% --version

if not exist ".venv\Scripts\python.exe" (
    echo Creating project virtual environment...
    %PY_CMD% -m venv .venv
    if errorlevel 1 (
        echo ERROR: Could not create virtual environment.
        pause
        exit /b 1
    )
)

echo Upgrading pip...
".venv\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 goto :failed

echo Installing core project packages...
".venv\Scripts\python.exe" -m pip install pandas chromadb streamlit plotly langgraph python-dotenv pydantic
if errorlevel 1 goto :failed

echo Checking SQLite...
".venv\Scripts\python.exe" -c "import sqlite3; print('SQLite OK:', sqlite3.sqlite_version)"
if errorlevel 1 goto :failed

echo Checking installed packages...
".venv\Scripts\python.exe" -c "import pandas, chromadb, streamlit, plotly, langgraph, dotenv, pydantic; print('Core packages OK')"
if errorlevel 1 goto :failed

echo.
echo SUCCESS: Python environment is ready.
echo.
echo To activate it manually in Command Prompt:
echo cd /d "%ROOT%"
echo .venv\Scripts\activate
echo.
echo Next step: open this project folder in Google Antigravity.
pause
exit /b 0

:failed
echo.
echo ERROR: Setup did not complete. Read the message above and share it for troubleshooting.
pause
exit /b 1
