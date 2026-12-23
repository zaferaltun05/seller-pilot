@echo off
rem Starts SellerPilot. The ledger is kept in the folder "data" next to this file.
cd /d "%~dp0"
set "PY=python"
where py >nul 2>nul && set "PY=py -3"
%PY% -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>nul
if errorlevel 1 (
  echo SellerPilot needs Python 3.11 or newer: https://www.python.org/downloads/
  echo SellerPilot icin Python 3.11 veya daha yenisi gerekir.
  pause
  exit /b 1
)
%PY% -m sellerpilot
if errorlevel 1 pause
