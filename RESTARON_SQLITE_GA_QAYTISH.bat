@echo off
setlocal DisableDelayedExpansion
cd /d "%~dp0"
if not exist "%~dp0tools\windows_database_switch.ps1" goto missing
echo RestAron - PostgreSQL dan SQLite ga qaytish (P7).
echo O'tishdan keyin savdo bo'lgan bo'lsa, hammasi yangi SQLite fayliga ko'chiriladi va solishtiriladi.
echo Savdo bo'lmagan bo'lsa, server o'tish paytidagi SQLite fayliga qaytadi.
echo Oldin PostgreSQL zaxirasi olinadi; eski SQLite fayli va PostgreSQL ma'lumoti o'chirilmaydi.
set "extra="
if /i "%~1"=="--discard-new-data" set "extra=-DiscardNewData"
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\windows_database_switch.ps1" -Action rollback %extra%
exit /b %errorlevel%
:missing
echo XATO: tools\windows_database_switch.ps1 topilmadi.
pause
exit /b 1
