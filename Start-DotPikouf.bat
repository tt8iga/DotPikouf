@echo off
setlocal DisableDelayedExpansion
set "app=%~dp0"

if not exist "%app%.venv\Scripts\python.exe" (
    echo Run Setup.bat before starting DotPikouf. 1>&2
    if "%~1"=="" pause
    exit /b 1
)

"%app%.venv\Scripts\python.exe" "%app%main.py" %*
set "result=%errorlevel%"
if not "%result%"=="0" if "%~1"=="" pause
exit /b %result%
