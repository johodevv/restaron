@echo off
setlocal DisableDelayedExpansion
REM RestAron - hammasini bitta oynada: yangilash, PostgreSQL va Redis o'rnatish, bazani ko'chirish.
REM Shu fayl RestAron papkasida (backend va tools yonida) turishi kerak.
REM Ish %TEMP% dagi nusxada bajariladi: yangilash bu faylni almashtirsa ham oyna buzilmaydi.
if /i "%~1"=="--run" goto run

set "ROOT=%~dp0."
if not exist "%ROOT%\backend\" goto notroot
if not exist "%ROOT%\tools\windows_update.ps1" goto notroot
net session >nul 2>&1
if errorlevel 1 goto elevate
copy /y "%~f0" "%TEMP%\RESTARON_TOLIQ_ORNATISH_ish.bat" >nul
if errorlevel 1 goto nocopy
REM One parsed block: nothing is read from this file again after the work starts.
(
call "%TEMP%\RESTARON_TOLIQ_ORNATISH_ish.bat" --run "%ROOT%"
call exit /b %%errorlevel%%
)

:elevate
echo Administrator ruxsati so'raladi. Windows oynasida Ha / Yes ni bosing.
set "SELF=%~f0"
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -Command "Start-Process -FilePath $env:SELF -Verb RunAs"
if errorlevel 1 goto denied
echo Ish yangi oynada davom etadi. Bu oyna yopiladi.
timeout /t 3 >nul
exit /b 0

:denied
echo Ruxsat berilmadi. Hech narsa o'zgartirilmadi.
pause
exit /b 1

:notroot
echo XATO: bu fayl RestAron papkasida emas.
echo Uni backend va tools papkalari turgan RestAron papkasiga qo'ying va qayta ishga tushiring.
pause
exit /b 1

:nocopy
echo XATO: vaqtinchalik nusxa yozilmadi: %TEMP%
pause
exit /b 1

REM ---------------------------------------------------------------- ish qismi (%TEMP% dagi nusxa)
:run
for %%I in ("%~2") do set "ROOT=%%~fI"
set "PS=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"
cd /d "%ROOT%"
title RestAron - to'liq o'rnatish
echo ================================================================
echo   RestAron - PostgreSQL va Redis ga to'liq o'tish
echo ================================================================
echo   Papka: %ROOT%
echo.
echo   1. Dastur GitHub dan yangilanadi.
echo   2. RestAron uchun alohida PostgreSQL va Redis o'rnatiladi
echo      C:\RestAronDB. AliPoster bazasiga tegilmaydi.
echo   3. SQLite bazasi PostgreSQL ga ko'chiriladi va solishtiriladi.
echo      Asl SQLite fayli o'zgarmaydi.
echo.
echo   Savdo tugaganidan keyin bajaring: server bir necha marta
echo   qisqa to'xtaydi. Internet kerak. Jami 10-20 daqiqa.
echo ================================================================
set "ans="
set /p "ans=Boshlash uchun ha deb yozing va Enter ni bosing: "
if /i not "%ans%"=="ha" goto cancelled

echo.
echo [1/3] Dastur GitHub dan yangilanmoqda...
"%PS%" -NoProfile -ExecutionPolicy Bypass -File "%ROOT%\tools\windows_update.ps1"
set "code=%errorlevel%"
if "%code%"=="2" echo OGOHLANTIRISH: server lokal ishladi, lekin domen tasdiqlanmadi. Davom etiladi.
if "%code%"=="2" set "code=0"
if not "%code%"=="0" goto failupdate
if not exist "%ROOT%\tools\windows_database_setup.ps1" goto oldcode
if not exist "%ROOT%\tools\windows_database_switch.ps1" goto oldcode

echo.
echo [2/3] PostgreSQL va Redis o'rnatilmoqda...
"%PS%" -NoProfile -ExecutionPolicy Bypass -File "%ROOT%\tools\windows_database_setup.ps1"
if errorlevel 1 goto failsetup

echo.
findstr /r /b /c:"DATABASE_URL.*postgres" "%ROOT%\backend\.env" >nul 2>&1
if not errorlevel 1 goto already
echo [3/3] Baza PostgreSQL ga ko'chirilmoqda...
"%PS%" -NoProfile -ExecutionPolicy Bypass -File "%ROOT%\tools\windows_database_switch.ps1" -Action switch
if errorlevel 1 goto failswitch

echo.
echo ================================================================
echo   TAYYOR: server PostgreSQL va Redis da ishlayapti.
echo ================================================================
goto finish

:already
echo [3/3] Server allaqachon PostgreSQL da ishlayapti. Ko'chirish kerak emas.
goto finish

:cancelled
echo Bekor qilindi. Hech narsa o'zgartirilmadi.
pause
exit /b 1

:failupdate
echo.
echo XATO [1/3]: yangilash tugamadi, kod %code%. Server eski kod va SQLite da qoldi.
echo Jurnal: %ROOT%\backups\updates\
pause
exit /b 1

:oldcode
echo.
echo XATO: yangilangan kodda baza vositalari yo'q. GitHub branchida yangi versiya borligini tekshiring.
echo Server SQLite da ishlashda davom etadi.
pause
exit /b 1

:failsetup
echo.
echo XATO [2/3]: PostgreSQL yoki Redis o'rnatilmadi. Server SQLite da ishlashda davom etadi.
echo Jurnal: %ROOT%\RESTARON_BAZA_ORNATISH.txt
pause
exit /b 1

:failswitch
echo.
echo XATO [3/3]: ko'chirish bajarilmadi. Server SQLite da qoldi, ma'lumot yo'qolmadi.
echo Jurnal: %ROOT%\backups\p7\
pause
exit /b 1

:finish
echo.
echo   Kassa va admin kompyuterida yangi dizayn: manzil oxiriga ?till=alipos
echo   Ofitsiant telefonida yangi dizayn: manzil oxiriga ?design=alipos
echo   Muammo bo'lsa SQLite ga qaytish: RESTARON_SQLITE_GA_QAYTISH.bat
echo.
pause
exit /b 0
