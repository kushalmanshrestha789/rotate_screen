@echo off
setlocal
set "APP=%~dp0dist\rotate_screen.exe"
if not exist "%APP%" if exist "%LOCALAPPDATA%\Programs\RotateScreen\rotate_screen.exe" set "APP=%LOCALAPPDATA%\Programs\RotateScreen\rotate_screen.exe"
if not exist "%APP%" if exist "%ProgramFiles%\RotateScreen\rotate_screen.exe" set "APP=%ProgramFiles%\RotateScreen\rotate_screen.exe"
if not exist "%APP%" (
    echo rotate_screen.exe not found. Run build.bat first.
    pause
    exit /b 1
)
tasklist /fi "IMAGENAME eq rotate_screen.exe" /nh 2>nul | find /i "rotate_screen.exe" >nul
if not errorlevel 1 (
    echo Rotate Screen is already running.
    exit /b 0
)
start "" "%APP%"
exit /b 0
