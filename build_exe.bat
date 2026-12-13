@echo off
cd /d "%~dp0"
py -3.12 -m pip install --upgrade pyinstaller
py -3.12 -m PyInstaller --onefile --noconsole --clean --name NebulaKit launcher.py
copy /Y dist\NebulaKit.exe NebulaKit.exe
echo.
echo Done. NebulaKit.exe is in the project folder.
pause