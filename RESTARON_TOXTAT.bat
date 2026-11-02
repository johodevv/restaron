@echo off
chcp 65001 >nul
title RestAron - Serverni Toxtatish
color 0C

echo.
echo  RestAron Server Toxtatilmoqda...
echo.

cd /d "%~dp0"

set PYTHON_PATH=%~dp0backend\.venv\Scripts\python.exe

if exist "%PYTHON_PATH%" (
    "%PYTHON_PATH%" "%~dp0server_manager.py" stop
    if errorlevel 1 exit /b 1
) else (
    echo  Python muhiti topilmadi. Jarayonlar toxtatilmadi.
    echo  backend\.venv muhitini tiklab, qayta urining.
    exit /b 1
)

echo.
echo  Server toxtatildi. Yana ishga tushirish uchun
echo  RESTARON_ISHGA_TUSHIR.bat faylini ishga tushiring.
echo.
timeout /t 3 /nobreak >nul
