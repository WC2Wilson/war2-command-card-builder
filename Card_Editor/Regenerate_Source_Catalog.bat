@echo off
setlocal
cd /d "%~dp0"
echo Regenerate source-backed card information only from the original installed 1.0.2.2818 executable.
echo No game or executable modifications will be made.
python "tools\generate_original_card_catalog.py"
if errorlevel 1 goto fail
python "tests\test_source_cards_and_profiles.py"
if errorlevel 1 goto fail
echo [PASS] Verified original source catalog regenerated. Restart editor to reload.
exit /b 0
:fail
echo [FAIL] Source regeneration refused; check original EXE signature and source report availability.
pause
exit /b 1