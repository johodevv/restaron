@echo off
setlocal DisableDelayedExpansion
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\windows_database_diagnostics.ps1"
set "result=%errorlevel%"
echo.
echo Yakuniy kod: %result%. Bu tekshiruv bazani ozgartirmaydi.
pause
exit /b %result%
