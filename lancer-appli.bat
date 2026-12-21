@echo off
rem Lance l'appli (serveur + interface) en arriere-plan et ouvre le navigateur. Double-clic.
rem Option : --arreter pour tout fermer (ou double-clic sur arreter-appli.bat).
cd /d "%~dp0"
set "PY=python"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
"%PY%" --version >nul 2>&1
if errorlevel 1 (
  echo Python est introuvable. Installer Python 3.11 ou plus recent depuis python.org ^(cocher "Add python.exe to PATH"^).
  pause
  exit /b 1
)
"%PY%" -m iretro.lancer %*
if errorlevel 1 pause
