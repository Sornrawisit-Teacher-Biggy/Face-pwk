@echo off
setlocal EnableExtensions
chcp 65001 >nul
title Face PWK intelligent
cd /d "%~dp0"
set "VPY="
if exist ".venv\Scripts\python.exe" set "VPY=%CD%\.venv\Scripts\python.exe"
if not defined VPY if exist ".pyexe" set /p VPY=<".pyexe"
if defined VPY if not exist "%VPY%" set "VPY="
if defined VPY goto :run
echo ยังไม่ได้ติดตั้ง - กำลังเรียก install.bat ...
call install.bat
if exist ".venv\Scripts\python.exe" set "VPY=%CD%\.venv\Scripts\python.exe"
if not defined VPY if exist ".pyexe" set /p VPY=<".pyexe"
if not defined VPY exit /b 1
:run
set PYTHONUTF8=1
"%VPY%" -m facepwk %*
pause
