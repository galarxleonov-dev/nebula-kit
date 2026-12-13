@echo off
cd /d "%~dp0"
set BV=build_venv
set PY=%BV%\Scripts\python.exe

if not exist "%PY%" (
    py -3.12 -m venv %BV% || goto fail
)
"%PY%" -m pip install --upgrade pip || goto fail
"%PY%" -m pip install torch --index-url https://download.pytorch.org/whl/cu126 || goto fail
"%PY%" -m pip install -r requirements.txt pyinstaller || goto fail

"%PY%" -m PyInstaller --noconfirm --clean --onefile --windowed ^
  --name NebulaKit --icon assets\NebulaKit.ico ^
  --add-data "assets;assets" --add-data "ui\locales;ui\locales" ^
  --collect-all diffusers --collect-all transformers --collect-all kernels ^
  --collect-all compel --collect-all accelerate --collect-all peft ^
  --copy-metadata diffusers --copy-metadata transformers --copy-metadata kernels ^
  --copy-metadata huggingface_hub --copy-metadata tokenizers --copy-metadata safetensors ^
  --copy-metadata accelerate --copy-metadata peft --copy-metadata regex --copy-metadata tqdm ^
  main.py || goto fail

for %%F in (dist\NebulaKit.exe) do echo Size: %%~zF bytes
echo.
echo Done: dist\NebulaKit.exe
pause
exit /b 0

:fail
echo Build failed. Scroll up for the first error.
pause
exit /b 1