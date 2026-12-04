@echo off
rem Builds dist\NinebotGT3D-BLE.exe on Windows 10/11. Requires Python 3.12+ on PATH.
setlocal
cd /d "%~dp0"

if not exist .venv\Scripts\python.exe python -m venv .venv || goto :fail
set "PYTHON=%CD%\.venv\Scripts\python.exe"
"%PYTHON%" -m ensurepip --upgrade || goto :fail
"%PYTHON%" -m pip install --upgrade pip || goto :fail
"%PYTHON%" -m pip install -r requirements.txt pyinstaller || goto :fail

"%PYTHON%" -m pytest -q || goto :fail

"%PYTHON%" -m PyInstaller --noconfirm --clean --onefile --windowed ^
    --name NinebotGT3D-BLE ^
    --collect-submodules bleak ^
    --collect-submodules winrt ^
    main.py || goto :fail

echo.
echo Build complete: dist\NinebotGT3D-BLE.exe
exit /b 0

:fail
echo.
echo Build failed. Read the messages above.
exit /b 1
