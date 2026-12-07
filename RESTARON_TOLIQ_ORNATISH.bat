@echo off
setlocal DisableDelayedExpansion
if not exist "%~dp0tools\windows_full_install.ps1" (
echo XATO: toliq ornatish vositasi topilmadi. Avval yangi paketdagi 1_YANGILASH.bat ni bajaring.
pause
exit /b 1
)
REM Parse before updating: replacing this BAT cannot change the running commands.
(
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\windows_full_install.ps1" -ProjectRoot "%~dp0." %*
call exit /b %%errorlevel%%
)
