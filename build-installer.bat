@echo off
REM Build the Windows installer with Inno Setup.
REM Requires Inno Setup 6: https://jrsoftware.org/isinfo.php
setlocal
pushd "%~dp0"

set ISCC=
if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"  set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if exist "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" set "ISCC=C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
if exist "C:\Program Files\Inno Setup 6\ISCC.exe"        set "ISCC=C:\Program Files\Inno Setup 6\ISCC.exe"

if "%ISCC%"=="" (
    echo Inno Setup not found. Install from https://jrsoftware.org/isinfo.php
    echo Then re-run this script.
    exit /b 1
)

if not exist dist\rotate_screen.exe (
    echo dist\rotate_screen.exe missing. Run build.bat first.
    exit /b 1
)

set "VERSION="
if exist ".venv\Scripts\python.exe" (
    for /f "delims=" %%v in ('".venv\Scripts\python.exe" tools\build.py --version') do set "VERSION=%%v"
)
if not defined VERSION (
    for /f "delims=" %%v in ('python tools\build.py --version') do set "VERSION=%%v"
)
if not defined VERSION (
    echo Could not read the app version from src\rotate_screen.pyw.
    exit /b 1
)

"%ISCC%" /DMyAppVersion=%VERSION% installer\installer.iss
if errorlevel 1 exit /b 1

echo.
echo Installer: %CD%\installer\output\RotateScreen-Setup-%VERSION%.exe
popd
endlocal
