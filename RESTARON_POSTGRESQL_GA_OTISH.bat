@echo off
setlocal DisableDelayedExpansion
cd /d "%~dp0"
if not exist "%~dp0tools\windows_database_switch.ps1" goto missing
if /i "%~1"=="--check" goto check
echo RestAron - SQLite bazasidan PostgreSQL va Redis ga o'tish (P7).
echo Avval RESTARON_BAZA_ORNATISH.bat bajarilgan bo'lishi kerak.
echo Savdo tugagach bajaring: server bir necha daqiqa to'xtaydi.
echo Ko'chirish solishtiriladi; farq bo'lsa server SQLite'da qoladi. Asl SQLite fayli o'zgarmaydi.
set "extra="
if /i "%~1"=="--reset-target" set "extra=-ResetTarget"
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\windows_database_switch.ps1" -Action switch %extra%
exit /b %errorlevel%
:check
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\windows_database_switch.ps1" -Action check
exit /b %errorlevel%
:missing
echo XATO: tools\windows_database_switch.ps1 topilmadi.
pause
exit /b 1
