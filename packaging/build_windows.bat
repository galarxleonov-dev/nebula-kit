@echo off
rem Builds the app folder (dist\NebulaKit) and then the installer (dist\NebulaKit-beta-v1.2-setup.exe).
cd /d "%~dp0\.."
python -m pip install -r requirements.txt pyinstaller || goto :fail
python -m PyInstaller packaging\NebulaKit.spec --noconfirm || goto :fail
rem Finds Inno Setup 7 or 6, whichever is installed.
set "ISCC=%ProgramFiles%\Inno Setup 7\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
"%ISCC%" packaging\NebulaKit.iss || goto :fail
echo.
echo Done: dist\NebulaKit-beta-v1.2-setup.exe
pause
exit /b 0
:fail
echo Build failed. Read the messages above.
pause
exit /b 1
