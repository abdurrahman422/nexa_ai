@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\.nexa-setup-complete" goto launch
py -3.13 --version >nul 2>&1
if not errorlevel 1 (
  py -3.13 setup_nexa.py
  goto installed
)
py -3.12 --version >nul 2>&1
if not errorlevel 1 (
  py -3.12 setup_nexa.py
  goto installed
)
py -3.11 --version >nul 2>&1
if not errorlevel 1 (
  py -3.11 setup_nexa.py
  goto installed
)
python --version >nul 2>&1
if not errorlevel 1 (
  python setup_nexa.py
  goto installed
)
where winget >nul 2>&1
if errorlevel 1 goto python_missing
echo Installing Python 3.12 for Nexa AI. This can take a few minutes.
winget install --id Python.Python.3.12 --exact --source winget --scope user --accept-package-agreements --accept-source-agreements
if errorlevel 1 goto python_missing
if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" (
  "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" setup_nexa.py
  goto installed
)
echo Python is installed. Close this console and open INSTALL_AND_START.cmd again.
pause
exit /b 1
:python_missing
echo Install Python 3.12 ^(64-bit^) from python.org with Add Python to PATH enabled, then run this launcher again.
pause
exit /b 1
:installed
if errorlevel 1 (
  echo Setup failed. Check the message above, then retry this launcher.
  pause
  exit /b 1
)
:launch
call start_nexa.cmd
