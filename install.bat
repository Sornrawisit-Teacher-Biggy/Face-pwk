@echo off
chcp 65001 >nul
title Face PWK intelligent - ติดตั้งระบบ
cd /d "%~dp0"
echo ============================================================
echo    Face PWK intelligent  ·  by BiGgy TeaCher
echo    ติดตั้งระบบจดจำใบหน้า โรงเรียนประสาทวิทยาคาร
echo ============================================================

set PY=
where py >nul 2>nul && set PY=py -3
if "%PY%"=="" ( where python >nul 2>nul && set PY=python )
if "%PY%"=="" (
  echo [!] ไม่พบ Python - กำลังติดตั้ง Python 3.12 ผ่าน winget ...
  winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements
  echo.
  echo [i] ติดตั้ง Python เสร็จแล้ว กรุณาปิดหน้าต่างนี้ แล้วดับเบิลคลิก install.bat อีกครั้ง
  pause
  exit /b 1
)

echo [1/3] สร้างสภาพแวดล้อม Python (.venv) ...
if not exist .venv ( %PY% -m venv .venv || goto :err )
call .venv\Scripts\activate.bat

echo [2/3] ติดตั้งไลบรารี (ครั้งแรกใช้เวลาหลายนาที) ...
python -m pip install --upgrade pip >nul
python -m pip install -r requirements.txt || goto :err

echo [3/3] ดาวน์โหลดโมเดล AI (ประมาณ 400 MB ครั้งเดียว) ...
python -m facepwk.models || goto :err

echo.
echo ✅ ติดตั้งเสร็จสมบูรณ์!  ดับเบิลคลิก start.bat เพื่อเริ่มใช้งาน
echo    (สร้างทางลัดบนเดสก์ท็อปให้แล้ว)
powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\Face PWK intelligent.lnk');$s.TargetPath='%~dp0start.bat';$s.WorkingDirectory='%~dp0';$s.IconLocation='%SystemRoot%\System32\shell32.dll,160';$s.Save()" >nul 2>nul
pause
exit /b 0

:err
echo.
echo ❌ ติดตั้งไม่สำเร็จ - ตรวจสอบอินเทอร์เน็ต แล้วลองใหม่อีกครั้ง
pause
exit /b 1
