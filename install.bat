@echo off
setlocal EnableExtensions
chcp 65001 >nul
title Face PWK intelligent - ติดตั้งระบบ
cd /d "%~dp0"
echo ============================================================
echo    Face PWK intelligent  ·  by BiGgy TeaCher
echo    ติดตั้งระบบจดจำใบหน้า โรงเรียนประสาทวิทยาคาร
echo ============================================================
echo    โฟลเดอร์: %CD%
echo.

rem ---------- 1) find a real, working Python 3.10 - 3.13 ----------
set "PY="
call :findpy
if defined PY goto :havepy
echo [!] ไม่พบ Python ที่ใช้งานได้ - กำลังติดตั้ง Python 3.12 ให้อัตโนมัติ ...
call :installpy
call :findpy
if not defined PY goto :nopy

:havepy
echo [OK] พบ Python: "%PY%"
"%PY%" --version

rem ---------- 2) virtual environment ----------
echo.
echo [1/3] สร้างสภาพแวดล้อม Python .venv ...
if exist ".venv" if not exist ".venv\Scripts\python.exe" (
  echo     ลบ .venv ที่เสียจากครั้งก่อน ...
  rmdir /s /q ".venv"
)
if not exist ".venv\Scripts\python.exe" "%PY%" -m venv ".venv"
set "VPY=%CD%\.venv\Scripts\python.exe"
if exist "%VPY%" goto :venvok
echo [!] สร้าง .venv ไม่ได้ - จะติดตั้งลง Python หลักแทน
set "VPY=%PY%"
:venvok
> ".pyexe" echo %VPY%
echo [OK] ใช้ Python: "%VPY%"

rem ---------- 3) libraries ----------
echo.
echo [2/3] ติดตั้งไลบรารี - ครั้งแรกใช้เวลาหลายนาที ...
"%VPY%" -m pip install --upgrade pip
"%VPY%" -m pip install -r requirements.txt
if errorlevel 1 goto :piperr

rem ---------- 4) models ----------
echo.
echo [3/3] ดาวน์โหลดโมเดล AI ประมาณ 400 MB ครั้งเดียว ...
"%VPY%" -m facepwk.models
if errorlevel 1 goto :modelerr

powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\Face PWK intelligent.lnk');$s.TargetPath='%~dp0start.bat';$s.WorkingDirectory='%~dp0';$s.IconLocation='%SystemRoot%\System32\shell32.dll,160';$s.Save()" >nul 2>nul
echo.
echo ============================================================
echo  ✅ ติดตั้งเสร็จสมบูรณ์!  ดับเบิลคลิก start.bat เพื่อเริ่มใช้งาน
echo     สร้างทางลัด "Face PWK intelligent" บนเดสก์ท็อปให้แล้ว
echo ============================================================
pause
exit /b 0

rem =================================================================
:findpy
rem common install locations first (skips the Microsoft Store stub)
for %%V in (312 313 311 310) do (
  if not defined PY call :trypy "%LocalAppData%\Programs\Python\Python%%V\python.exe"
  if not defined PY call :trypy "%ProgramFiles%\Python%%V\python.exe"
  if not defined PY call :trypy "C:\Python%%V\python.exe"
)
if not defined PY for /f "usebackq delims=" %%I in (`py -3 -c "import sys;print(sys.executable)" 2^>nul`) do call :trypy "%%I"
if not defined PY for /f "usebackq delims=" %%I in (`python -c "import sys;print(sys.executable)" 2^>nul`) do call :trypy "%%I"
exit /b 0

:trypy
if not exist "%~1" exit /b 0
echo %~1 | find /i "WindowsApps" >nul && exit /b 0
"%~1" -c "import sys,venv;assert (3,10)<=sys.version_info[:2]<=(3,13)" >nul 2>nul && set "PY=%~1"
exit /b 0

:installpy
where winget >nul 2>nul
if errorlevel 1 goto :installpy_web
winget install -e --id Python.Python.3.12 --scope user --silent --accept-source-agreements --accept-package-agreements
exit /b 0
:installpy_web
echo     ไม่มี winget - ดาวน์โหลดตัวติดตั้งจาก python.org ...
curl -L -o "%TEMP%\python-3.12-installer.exe" https://www.python.org/ftp/python/3.12.8/python-3.12.8-amd64.exe
"%TEMP%\python-3.12-installer.exe" /quiet InstallAllUsers=0 PrependPath=1 Include_launcher=1 Include_test=0
exit /b 0

:nopy
echo.
echo ❌ ยังไม่พบ Python ที่ใช้งานได้
echo    กรุณาติดตั้ง Python 3.12 จาก https://www.python.org/downloads/windows/
echo    ตอนติดตั้งให้ติ๊ก "Add python.exe to PATH" แล้วดับเบิลคลิก install.bat อีกครั้ง
pause
exit /b 1

:piperr
echo.
echo ❌ ติดตั้งไลบรารีไม่สำเร็จ - ดูข้อความสีแดงด้านบน
echo    ตรวจสอบอินเทอร์เน็ต แล้วดับเบิลคลิก install.bat อีกครั้ง
pause
exit /b 1

:modelerr
echo.
echo ❌ ดาวน์โหลดโมเดลไม่สำเร็จ - ตรวจสอบอินเทอร์เน็ต แล้วดับเบิลคลิก install.bat อีกครั้ง
pause
exit /b 1
