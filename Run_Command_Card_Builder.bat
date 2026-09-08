@echo off
cd /d "%~dp0"
py -3 war2_command_card_builder.py
if errorlevel 1 python war2_command_card_builder.py
pause
