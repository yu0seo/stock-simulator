@echo off
setlocal
if not exist "%~dp0.venv\Scripts\python.exe" (
    echo Python environment missing. Follow the installation steps in README.md.
    pause
    exit /b 1
)
"%~dp0.venv\Scripts\python.exe" -u "%~dp0scripts\run_app.py"
if errorlevel 1 (
    pause
    exit /b 1
)
