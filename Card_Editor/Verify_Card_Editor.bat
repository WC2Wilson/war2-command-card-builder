@echo off
setlocal
cd /d "%~dp0"
echo [1/3] Independently validating original source cards and JSON v2 examples...
python "tests\test_source_cards_and_profiles.py"
if errorlevel 1 goto fail
echo [2/3] Checking the compiled x86 editor's JSON serialization and legacy project handling...
start "" /wait "%~dp0War2CardEditor.exe" --selftest
if errorlevel 1 goto fail
if not exist "tests\EDITOR_SELFTEST_RESULTS.txt" goto fail
findstr /B /C:"FAIL" "tests\EDITOR_SELFTEST_RESULTS.txt" >nul
if not errorlevel 1 goto fail
type "tests\EDITOR_SELFTEST_RESULTS.txt"
echo [3/3] Checking actual WinForms controls, Mage/Blizzard and native full-card edits (no game launch)...
start "" /wait "%~dp0War2CardEditor.exe" --guitest
if errorlevel 1 goto fail
if not exist "tests\GUI_SMOKE_RESULTS.txt" goto fail
findstr /B /C:"FAIL" "tests\GUI_SMOKE_RESULTS.txt" >nul
if not errorlevel 1 goto fail
type "tests\GUI_SMOKE_RESULTS.txt"
echo [3b/3] Running no-game-assets GUI fallback test...
set "WAR2_NO_GAME_ART=1"
start "" /wait "%~dp0War2CardEditor.exe" --guitest
set "WAR2_NO_GAME_ART="
if errorlevel 1 goto fail
if not exist "tests\GUI_SMOKE_RESULTS.txt" goto fail
findstr /B /C:"FAIL" "tests\GUI_SMOKE_RESULTS.txt" >nul
if not errorlevel 1 goto fail
findstr /C:"PASS missing-game-asset fallback" "tests\GUI_SMOKE_RESULTS.txt" >nul
if errorlevel 1 goto fail
echo [PASS] GUI also works without any artwork or installed game.
echo.
echo [PASS] Card Editor: ALL 3 validation stages PASSED. Game EXE, process and assets untouched.
exit /b 0
:fail
echo.
echo [FAIL] Card Editor verification FAILED. Check the validation reports in tests.
exit /b 1