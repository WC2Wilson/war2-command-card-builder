@echo off
setlocal
cd /d "%~dp0"
echo Starting the preserved Python v3.4 live command-card builder.
py -3 "war2_command_card_builder.py"
if errorlevel 1 python "war2_command_card_builder.py"
pause