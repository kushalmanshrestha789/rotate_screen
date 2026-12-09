@echo off
REM Run the unit tests for the rotate-screen app.
setlocal
pushd "%~dp0"

set "PY="
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -c "import win32api, rotatescreen" >nul 2>&1
    if not errorlevel 1 set "PY=.venv\Scripts\python.exe"
)
if not defined PY (
    python -c "import win32api, rotatescreen" >nul 2>&1
    if not errorlevel 1 set "PY=python"
)
if not defined PY (
    py -3.13 -c "import win32api, rotatescreen" >nul 2>&1
    if not errorlevel 1 set "PY=py -3.13"
)
if not defined PY (
    echo Python with pywin32 and rotatescreen was not found.
    echo Run build.bat once to install dependencies into .venv.
    exit /b 1
)

echo Running tests with: %PY%
%PY% -m unittest discover -s tests -v
if errorlevel 1 (
    echo.
    echo TESTS FAILED.
    exit /b 1
)

echo.
echo All tests passed.
popd
endlocal
