@echo off
cd /d "%~dp0"
set PYEXE=
py -3.12 --version >nul 2>&1 && set PYEXE=py -3.12
if not defined PYEXE (
    python -c "import sys; sys.exit(0 if sys.version_info[:2]==(3,12) else 1)" >nul 2>&1 && set PYEXE=python
)
if not defined PYEXE (
    echo Python 3.12 is required. Install it from python.org, tick "Add python.exe to PATH", then run setup again.
    pause
    exit /b 1
)
if not exist .venv\Scripts\python.exe (
    %PYEXE% -m venv .venv
    if errorlevel 1 (
        echo Could not create the environment.
        pause
        exit /b 1
    )
)
.venv\Scripts\python.exe -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 (
    echo Package install failed. Check the internet connection and try again.
    pause
    exit /b 1
)
.venv\Scripts\python.exe -m pip install --disable-pip-version-check torch
if errorlevel 1 (
    echo PyTorch install failed.
    pause
    exit /b 1
)
exit /b 0