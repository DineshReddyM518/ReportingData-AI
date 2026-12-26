@echo off
setlocal
title WhatsApp Agent System - Folder Setup

set "ROOT=%~dp0WhatsApp_3Agent_AI_System"
echo Creating project folders under:
echo   "%ROOT%"
echo.

for %%D in (
    "01_input"
    "02_processing"
    "03_data\database"
    "03_data\processed"
    "03_data\exports"
    "03_data\backups"
    "04_memory\knowledge"
    "04_memory\business_rules"
    "04_memory\corrections"
    "04_memory\approved_examples"
    "04_memory\skills"
    "04_memory\vector_store"
    "05_agents\agent1_intake"
    "05_agents\agent2_implementation"
    "05_agents\agent3_review"
    "06_dashboard"
    "07_outputs"
    "08_logs"
    "09_automation"
    "10_src\ingestion"
    "10_src\parsing"
    "10_src\database"
    "10_src\embeddings"
    "10_src\vector_memory"
    "10_src\agents"
    "10_src\orchestration"
    "10_src\validation"
    "11_tests"
    "12_documentation"
    "13_archive"
) do (
    if not exist "%ROOT%\%%~D" (
        mkdir "%ROOT%\%%~D"
        if errorlevel 1 (
            echo ERROR: Failed to create "%ROOT%\%%~D"
            pause
            exit /b 1
        )
    )
)

echo.
echo SUCCESS: Project folder structure is ready at:
echo   "%ROOT%"
echo.
pause
exit /b 0
