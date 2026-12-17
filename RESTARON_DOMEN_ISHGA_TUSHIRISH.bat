@echo off
setlocal DisableDelayedExpansion
cd /d "%~dp0"
if not exist "%~dp0backend\.venv\Scripts\python.exe" (
echo XATO: Python muhiti topilmadi. Avval RestAron ni ornating.
pause
exit /b 1
)
echo RestAron serveri va sozlangan Cloudflare domeni ishga tushirilmoqda.
echo Server ishlashi uchun shu oynani ochiq qoldiring.
"%~dp0backend\.venv\Scripts\python.exe" -X utf8 -u "%~dp0server_manager.py" serve
set "result=%errorlevel%"
if not "%result%"=="0" echo XATO: server toxtadi, kod %result%. server.log va uvicorn.log ni tekshiring.
pause
exit /b %result%
