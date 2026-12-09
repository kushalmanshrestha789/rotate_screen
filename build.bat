@echo off
REM Build a single-file Windows EXE for the rotate-screen hotkey tool.
REM Output: dist\rotate_screen.exe
setlocal
pushd "%~dp0"

set "PY="
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -c "import win32api, rotatescreen, PyInstaller" >nul 2>&1
    if not errorlevel 1 set "PY=.venv\Scripts\python.exe"
)
if not defined PY (
    python -c "import win32api, rotatescreen, PyInstaller" >nul 2>&1
    if not errorlevel 1 set "PY=python"
)
if not defined PY (
    py -3.13 -c "import win32api, rotatescreen, PyInstaller" >nul 2>&1
    if not errorlevel 1 set "PY=py -3.13"
)

if not defined PY (
    echo Dependencies missing. Installing into .venv...
    if not exist ".venv" python -m venv .venv
    ".venv\Scripts\python.exe" -m pip install --upgrade pip
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt pyinstaller
    if errorlevel 1 (
        echo Could not install dependencies. Check your internet connection / pip index.
        exit /b 1
    )
    set "PY=.venv\Scripts\python.exe"
)

if not exist "assets\rotate-screen.ico" (
    echo assets\rotate-screen.ico missing. Run scripts\make_icon.ps1 first.
    exit /b 1
)

echo Building rotate_screen.exe with: %PY%
%PY% -m PyInstaller --noconfirm --onefile --noconsole --name rotate_screen --distpath dist --workpath build --specpath build --icon "%CD%\assets\rotate-screen.ico" --add-data "%CD%\assets\rotate-screen.ico;assets" src\rotate_screen.pyw

if errorlevel 1 (
    echo Build FAILED.
    exit /b 1
)

echo.
echo Done. EXE: %CD%\dist\rotate_screen.exe
popd
endlocal
