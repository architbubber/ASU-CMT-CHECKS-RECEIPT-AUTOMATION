@echo off
setlocal EnableExtensions DisableDelayedExpansion
pushd "%~dp0" || exit /b 1
title Checks Receipt List

if not exist "create_checks_receipt_list.py" goto missing
if not exist "launch_checks_receipt_list.py" goto missing
if exist ".venv\Scripts\python.exe" goto dependencies

echo Creating a local Python environment...
where py >nul 2>&1
if errorlevel 1 goto use_python
py -3 -m venv ".venv"
if not errorlevel 1 goto dependencies

:use_python
where python >nul 2>&1
if errorlevel 1 goto no_python
python -m venv ".venv"
if errorlevel 1 goto failed

:dependencies
set "VENV_PYTHON=.venv\Scripts\python.exe"
if not exist "%VENV_PYTHON%" goto failed
"%VENV_PYTHON%" -u "app_updater.py"
if errorlevel 1 goto failed
popd
exit /b 0

:missing
echo Extract the ZIP and keep both Python scripts next to this launcher.
goto failed

:no_python
echo Python 3 was not found. Install Python 3 for Windows with Tkinter, then try again.

:failed
echo.
echo The receipt list launcher could not finish. See the message above.
pause
popd
exit /b 1
