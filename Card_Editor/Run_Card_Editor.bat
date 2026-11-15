@echo off
setlocal
cd /d "%~dp0"
if not exist "War2CardEditor.exe" (
  echo [ERROR] War2CardEditor.exe missing. Run Build_Card_Editor.bat first.
  pause
  exit /b 1
)
start "" "%~dp0War2CardEditor.exe"
exit /b 0