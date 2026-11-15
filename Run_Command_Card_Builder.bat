@echo off
setlocal
cd /d "%~dp0"
if exist "Card_Editor\Run_Card_Editor.bat" (
  call "%~dp0Card_Editor\Run_Card_Editor.bat"
  exit /b %errorlevel%
)
echo [ERROR] Missing Card_Editor. Download the complete repository or release ZIP.
pause
exit /b 1