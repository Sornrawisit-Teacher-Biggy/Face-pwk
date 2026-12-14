@echo off
chcp 65001 >nul
title Face PWK intelligent
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo ยังไม่ได้ติดตั้ง - กำลังเรียก install.bat ...
  call install.bat || exit /b 1
)
set PYTHONUTF8=1
.venv\Scripts\python.exe -m facepwk %*
pause
