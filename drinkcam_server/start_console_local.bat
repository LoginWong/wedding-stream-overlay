@echo off
REM Drink/Kiss/Toast cam control server - Windows, loopback only.
REM Nothing outside this PC can reach it, so no token is involved.
REM Use start_console_lan.bat to drive it from a phone.
REM
REM Override the port with:  set DRINKCAM_PORT=9000  before running.
setlocal
cd /d "%~dp0"

if "%DRINKCAM_PORT%"=="" set "DRINKCAM_PORT=8787"
REM Keep the project folder clean - no __pycache__ next to the show files.
set "PYTHONDONTWRITEBYTECODE=1"

REM --- locate a usable Python 3.8+ -------------------------------------------
set "PY="
where py >nul 2>nul
if not errorlevel 1 set "PY=py -3"
if not defined PY (
    where python >nul 2>nul || goto nopython
    set "PY=python"
)

%PY% -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 8) else 1)" >nul 2>nul
if errorlevel 1 goto badversion

for /f "delims=" %%v in ('%PY% -V 2^>^&1') do set "PYVER=%%v"
echo interpreter : %PY%  (%PYVER%)
echo.

%PY% server.py  --port %DRINKCAM_PORT% %*
goto done

:nopython
echo.
echo   Python 3.8 or newer was not found on PATH.
echo.
echo   Install it from https://www.python.org/downloads/windows/
echo   and tick "Add python.exe to PATH" during setup.
echo.
goto done

:badversion
echo.
echo   The Python on PATH is older than 3.8. Install a current version from
echo   https://www.python.org/downloads/windows/
echo.
goto done

:done
echo.
echo Server stopped. Press any key to close.
pause >nul
