@echo off
where py >nul 2>&1
if errorlevel 1 (
    python "%~dp0OrcaBricks_any.py" --edit-config
) else (
    py -3 "%~dp0OrcaBricks_any.py" --edit-config
)
if errorlevel 1 pause
