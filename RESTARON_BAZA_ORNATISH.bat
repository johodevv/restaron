@echo off
setlocal DisableDelayedExpansion
cd /d "%~dp0"
if /i "%~1"=="--check" goto check
if not exist "%~dp0tools\windows_database_setup.ps1" goto missing
echo RestAron - PostgreSQL va Redis bazasini o'rnatish (P6)
echo AliPoster yoki boshqa dasturning bazasiga tegilmaydi: alohida papka, xizmat va port.
echo RestAron serveri to'xtatilmaydi va SQLite'da ishlashda davom etadi.
echo Windows ruxsat oynasi chiqsa, Ha / Yes ni bosing.
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\windows_database_setup.ps1"
set "result=%errorlevel%"
echo.
if not "%result%"=="0" echo Natija kodi: %result%. Jurnal: RESTARON_BAZA_ORNATISH.txt
pause
exit /b %result%
:check
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\windows_database_setup.ps1" -CheckOnly
exit /b %errorlevel%
:missing
echo XATO: tools\windows_database_setup.ps1 topilmadi.
pause
exit /b 1
