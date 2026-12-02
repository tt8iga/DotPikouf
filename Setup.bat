@echo off
setlocal DisableDelayedExpansion
pushd "%~dp0" || exit /b 1
set "venv_python=.venv\Scripts\python.exe"

if exist "%venv_python%" goto install

py -3.14 -c "import struct, sys; sys.exit(sys.version_info[:2] != (3, 14) or struct.calcsize('P') != 8)" >nul 2>&1
if not errorlevel 1 (
    py -3.14 -m venv .venv
) else (
    python -c "import struct, sys; sys.exit(sys.version_info[:2] != (3, 14) or struct.calcsize('P') != 8)" >nul 2>&1
    if errorlevel 1 goto missing
    python -m venv .venv
)
if errorlevel 1 goto failed

:install
"%venv_python%" -c "import struct, sys, tkinter; sys.exit(sys.version_info[:2] != (3, 14) or struct.calcsize('P') != 8)"
if errorlevel 1 goto invalid
"%venv_python%" -m pip install -r requirements.txt
if errorlevel 1 goto failed
"%venv_python%" -c "from PIL import Image, ImageTk"
if errorlevel 1 goto failed
echo Setup complete. Run Start-DotPikouf.bat to open the editor.
popd
exit /b 0

:missing
echo Install 64-bit Python 3.14 from https://www.python.org/downloads/windows/ 1>&2
goto failed

:invalid
echo The local .venv needs 64-bit Python 3.14 with Tcl/Tk. Rename .venv and retry setup. 1>&2

:failed
echo DotPikouf setup did not finish. See the error above and README.md. 1>&2
if /i not "%~1"=="--no-pause" pause
popd
exit /b 1
