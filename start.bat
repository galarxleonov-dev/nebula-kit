@echo off
rem Nebula Kit: installs everything it needs the first time, then starts the app.
rem No Python needed: a private Python 3.12 is downloaded into this folder (.python, .venv).
rem To reinstall from scratch, delete the .venv folder. Extra arguments are passed to the app.
setlocal EnableExtensions
cd /d "%~dp0"
title Nebula Kit
set "UV_INSTALL_DIR=%CD%\.uv"
set "UV_NO_MODIFY_PATH=1"
set "UV_PYTHON_INSTALL_DIR=%CD%\.python"
set "PY=.venv\Scripts\python.exe"

if exist "%PY%" if exist ".venv\nk_ready.txt" goto run

echo ============================================
echo  Nebula Kit - first start: installing
echo  (several GB are downloaded; this happens once)
echo ============================================

rem ---- 1. private Python 3.12
"%PY%" -c "import sys, pip; sys.exit(sys.version_info[:2] != (3, 12))" >nul 2>&1
if not errorlevel 1 goto have_python
set "UV=.uv\uv.exe"
if not exist "%UV%" (
    echo Downloading the uv tool ...
    powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/install.ps1 | iex"
)
if not exist "%UV%" set "UV=.uv\bin\uv.exe"
if not exist "%UV%" goto fail
echo Downloading Python 3.12 ...
"%UV%" venv --clear --seed --managed-python --python 3.12 .venv
if errorlevel 1 goto fail
:have_python

rem ---- 2. app libraries
echo Installing the app libraries ...
"%PY%" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto fail

rem ---- 3. PyTorch: the CUDA build for NVIDIA cards, otherwise the standard (CPU) build
"%PY%" -c "import torch" >nul 2>&1
if not errorlevel 1 goto have_torch
nvidia-smi >nul 2>&1
if errorlevel 1 (
    echo No NVIDIA graphics card found. Installing PyTorch for the processor ...
    "%PY%" -m pip install --disable-pip-version-check torch
) else (
    echo NVIDIA graphics card found. Installing PyTorch with CUDA ...
    "%PY%" -m pip install --disable-pip-version-check torch --index-url https://download.pytorch.org/whl/cu126
)
if errorlevel 1 goto fail
:have_torch

rem ---- 4. every other package the AI tools use (same list the app checks on its splash)
echo Installing the AI packages ...
"%PY%" -c "import sys; sys.path.insert(0, '.'); from ai import runtime; m = runtime.missing(); print('To install:', m or 'nothing'); ok, msg = runtime.install(m, print) if m else (True, 'ok'); print(msg); sys.exit(0 if ok else 1)"
if errorlevel 1 echo Some AI packages could not be installed. The app still starts and will say what is missing.

rem optional: lets the engine upscale with your own model files
"%PY%" -m pip install --disable-pip-version-check spandrel >nul 2>&1

echo ready> ".venv\nk_ready.txt"
echo Installation finished.

:run
"%PY%" main.py %*
if errorlevel 1 goto fail
exit /b 0

:fail
echo.
echo Something went wrong. Copy the messages above and send them for help.
pause
exit /b 1
