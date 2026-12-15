@echo off
setlocal EnableExtensions
cd /d "%~dp0"
set "STEP=Checking project files"
echo ========================================
echo       MediaDownloader Windows build
echo ========================================
echo Project: %CD%
if not exist "main.py" goto missing
if not exist "engine.py" goto missing
if not exist "requirements-build.txt" goto missing

set "STEP=Finding a compatible Python installation"
set "CHECK=import sys,struct; import tkinter; sys.exit(0 if sys.version_info[:2] in [(3,10),(3,11),(3,12),(3,13),(3,14)] and struct.calcsize('P') == 8 else 1)"
py -3.12 -c "%CHECK%" >nul 2>&1
if not errorlevel 1 goto py312
py -3.13 -c "%CHECK%" >nul 2>&1
if not errorlevel 1 goto py313
py -3.14 -c "%CHECK%" >nul 2>&1
if not errorlevel 1 goto py314
py -3.11 -c "%CHECK%" >nul 2>&1
if not errorlevel 1 goto py311
py -3.10 -c "%CHECK%" >nul 2>&1
if not errorlevel 1 goto py310
python -c "%CHECK%" >nul 2>&1
if not errorlevel 1 goto pythonpath
echo No compatible 64-bit Python with Tkinter was found.
echo Install Python 3.12 from https://www.python.org/downloads/
echo Enable the Python launcher and Add Python to PATH in the installer.
goto failed

:py312
set "PY=py -3.12"
goto setup
:py313
set "PY=py -3.13"
goto setup
:py314
set "PY=py -3.14"
goto setup
:py311
set "PY=py -3.11"
goto setup
:py310
set "PY=py -3.10"
goto setup
:pythonpath
set "PY=python"

:setup
echo Using %PY%
%PY% --version
set "STEP=Creating the virtual environment"
%PY% -m venv ".venv-build"
if errorlevel 1 goto failed
set "VPY=%CD%\.venv-build\Scripts\python.exe"
if not exist "%VPY%" goto failed
set "STEP=Installing build dependencies"
"%VPY%" -m pip install --upgrade pip
if errorlevel 1 goto failed
"%VPY%" -m pip install -r requirements-build.txt
if errorlevel 1 goto failed
set "STEP=Running automated tests"
"%VPY%" -m unittest discover -s tests -v
if errorlevel 1 goto failed
set "STEP=Packaging the Windows executable"
"%VPY%" -m PyInstaller --noconfirm --clean --onefile --windowed --name MediaDownloader --distpath "%CD%\dist" main.py
if errorlevel 1 goto failed
if not exist "%CD%\dist\MediaDownloader.exe" goto failed
echo.
echo BUILD SUCCESSFUL: "%CD%\dist\MediaDownloader.exe"
start "" "%CD%\dist"
pause
exit /b 0

:missing
echo Extract the entire source ZIP first, then place this BAT next to main.py.
:failed
echo.
echo BUILD FAILED during: %STEP%
echo Read the error above. If you need help, send a screenshot of this window.
pause
exit /b 1
