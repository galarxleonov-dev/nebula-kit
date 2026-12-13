@echo off
cd /d "%~dp0"
set PY=.venv\Scripts\python.exe

if not exist "%PY%" (
    echo ERROR: .venv was not found. Run start.bat once first.
    pause
    exit /b 1
)

"%PY%" -m pip install --upgrade pyinstaller
if errorlevel 1 (
    echo ERROR: could not install PyInstaller.
    pause
    exit /b 1
)

"%PY%" -m PyInstaller --onefile --noconsole --clean --name NebulaKit --icon assets\NebulaKit.ico launcher.py
if errorlevel 1 (
    echo ERROR: the PyInstaller build failed. Scroll up for the first error.
    pause
    exit /b 1
)

copy /Y dist\NebulaKit.exe NebulaKit.exe
if errorlevel 1 (
    echo ERROR: could not copy NebulaKit.exe.
    pause
    exit /b 1
)

echo.
echo Done. NebulaKit.exe is in the project folder.
pause