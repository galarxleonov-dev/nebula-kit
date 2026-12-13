@echo off
rem Nebula Kit: replaces the CPU-only PyTorch with the NVIDIA (CUDA) build, so images are made on the graphics card.
rem Close Nebula Kit first. Needs an NVIDIA card and its driver. About 2-3 GB is downloaded.
setlocal EnableExtensions
cd /d "%~dp0"
title Nebula Kit - GPU PyTorch
set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"

echo ============================================
echo  Nebula Kit - installing PyTorch for NVIDIA
echo  Close Nebula Kit before you continue.
echo ============================================
pause

"%PY%" -c "import sys; sys.path.insert(0, '.'); from ai import runtime; ok, msg = runtime.install_cuda_torch(print); print(); print(msg); sys.exit(0 if ok else 1)"
if errorlevel 1 goto fail
echo.
echo Done. You can start Nebula Kit now.
pause
exit /b 0

:fail
echo.
echo Something went wrong. Copy the messages above and send them for help.
pause
exit /b 1
