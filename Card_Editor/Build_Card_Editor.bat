@echo off
setlocal
cd /d "%~dp0"
set "CSC=%SystemRoot%\Microsoft.NET\Framework\v4.0.30319\csc.exe"
if not exist "%CSC%" (
  echo [ERROR] .NET Framework C# compiler unavailable. Use the supplied compiled War2CardEditor.exe.
  pause
  exit /b 1
)
echo [1/2] Building actual x86 WinForms Card Editor executable from source...
"%CSC%" /nologo /target:winexe /platform:x86 /optimize+ /r:System.Windows.Forms.dll /r:System.Drawing.dll /r:System.Web.Extensions.dll /r:System.Core.dll /out:"War2CardEditor.exe" "src\War2CardEditor.cs"
if errorlevel 1 goto fail
echo [2/2] Running source catalog, format and actual form smoke validations...
call "%~dp0Verify_Card_Editor.bat"
if errorlevel 1 goto fail
echo [PASS] The actual Card Editor has been rebuilt, without modifying Warcraft II.
exit /b 0
:fail
echo [FAIL] Build or validation failed. Kept original 1.3.0 backup.
pause
exit /b 1