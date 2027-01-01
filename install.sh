#!/usr/bin/env bash
# Face PWK intelligent - installer for macOS / Linux
# Mac: double-click "install.command" (it runs this file in Terminal).
cd "$(dirname "$0")" || exit 1
echo "============================================================"
echo "   Face PWK intelligent  ·  by BiGgy TeaCher"
echo "   ติดตั้งระบบจดจำใบหน้า โรงเรียนประสาทวิทยาคาร"
echo "============================================================"
echo "   โฟลเดอร์: $PWD"
echo

fail() { echo; echo "❌ $1"; echo; [ -t 0 ] && read -r -p "กด Enter เพื่อปิดหน้าต่าง " _; exit 1; }

# ---------- 1) find a real Python 3.10 - 3.13 ----------
good_py() { "$1" -c "import sys,venv;assert (3,10)<=sys.version_info[:2]<=(3,13)" >/dev/null 2>&1; }
find_py() {
  PY=""
  for c in "$PYTHON" \
           /Library/Frameworks/Python.framework/Versions/3.12/bin/python3 \
           /Library/Frameworks/Python.framework/Versions/3.13/bin/python3 \
           /Library/Frameworks/Python.framework/Versions/3.11/bin/python3 \
           /Library/Frameworks/Python.framework/Versions/3.10/bin/python3 \
           /opt/homebrew/bin/python3.12 /opt/homebrew/bin/python3.13 /opt/homebrew/bin/python3.11 \
           /usr/local/bin/python3.12 /usr/local/bin/python3.13 /usr/local/bin/python3.11 \
           python3.12 python3.13 python3.11 python3.10 python3; do
    [ -n "$c" ] || continue
    p=$(command -v "$c" 2>/dev/null) || continue
    if good_py "$p"; then PY="$p"; return 0; fi
  done
  return 1
}

if ! find_py; then
  if [ "$(uname)" = "Darwin" ]; then
    echo "[!] ไม่พบ Python 3.10 - 3.13 ในเครื่อง Mac นี้"
    if command -v brew >/dev/null 2>&1; then
      echo "    กำลังติดตั้ง Python 3.12 ด้วย Homebrew ..."
      brew install python@3.12 || true
    else
      PKG="/tmp/python-3.12.8-macos11.pkg"
      echo "    กำลังดาวน์โหลดตัวติดตั้ง Python 3.12 จาก python.org ..."
      curl -fL -o "$PKG" https://www.python.org/ftp/python/3.12.8/python-3.12.8-macos11.pkg \
        || fail "ดาวน์โหลด Python ไม่สำเร็จ - ตรวจสอบอินเทอร์เน็ต แล้วดับเบิลคลิก install.command อีกครั้ง"
      echo "    👉 หน้าต่างติดตั้ง Python จะเปิดขึ้น ให้กด Continue / Agree / Install จนเสร็จ"
      open -W "$PKG" 2>/dev/null || open "$PKG"
    fi
    find_py || fail "ยังไม่พบ Python - ติดตั้ง Python 3.12 จาก https://www.python.org/downloads/macos/ ให้เสร็จ แล้วดับเบิลคลิก install.command อีกครั้ง"
  else
    fail "ไม่พบ Python 3.10 - 3.13 - ติดตั้งด้วย: sudo apt install python3 python3-venv แล้วรัน ./install.sh อีกครั้ง"
  fi
fi
echo "[OK] พบ Python: $PY ($("$PY" --version 2>&1))"

# ---------- 2) virtual environment ----------
echo
echo "[1/3] สร้างสภาพแวดล้อม Python .venv ..."
if [ -d .venv ] && ! good_py .venv/bin/python; then
  echo "    ลบ .venv ที่เสียหรือเป็นเวอร์ชันเก่า ..."
  rm -rf .venv
fi
[ -x .venv/bin/python ] || "$PY" -m venv .venv || fail "สร้าง .venv ไม่ได้"
VPY="$PWD/.venv/bin/python"

# ---------- 3) libraries ----------
echo
echo "[2/3] ติดตั้งไลบรารี - ครั้งแรกใช้เวลาหลายนาที ..."
"$VPY" -m pip install --upgrade pip
"$VPY" -m pip install -r requirements.txt || fail "ติดตั้งไลบรารีไม่สำเร็จ - ดูข้อความด้านบน ตรวจสอบอินเทอร์เน็ต แล้วลองใหม่"

# ---------- 4) models ----------
echo
echo "[3/3] ดาวน์โหลดโมเดล AI ประมาณ 720 MB ครั้งเดียว ..."
"$VPY" -m facepwk.models || fail "ดาวน์โหลดโมเดลไม่สำเร็จ - ตรวจสอบอินเทอร์เน็ต แล้วลองใหม่"
echo
"$VPY" -m facepwk.doctor || true          # self-check: models load, speed of this computer

# ---------- 5) Mac niceties ----------
if [ "$(uname)" = "Darwin" ]; then
  chmod +x install.sh start.sh install.command start.command 2>/dev/null
  # files from a downloaded ZIP are "quarantined" - clear it so start.command opens without warnings
  xattr -dr com.apple.quarantine . 2>/dev/null || true
  # Desktop shortcut
  SC="$HOME/Desktop/Face PWK intelligent.command"
  printf '#!/bin/bash\nexec "%s/start.sh"\n' "$PWD" > "$SC" && chmod +x "$SC"
  echo "    สร้างทางลัด \"Face PWK intelligent\" บนเดสก์ท็อปให้แล้ว"
fi

echo
echo "============================================================"
if [ "$(uname)" = "Darwin" ]; then
  echo " ✅ ติดตั้งเสร็จสมบูรณ์!  ดับเบิลคลิก start.command (หรือทางลัดบนเดสก์ท็อป)"
  echo "    ครั้งแรก Mac จะถามสิทธิ์ใช้กล้อง ให้กด \"อนุญาต / OK\""
else
  echo " ✅ ติดตั้งเสร็จสมบูรณ์!  รัน ./start.sh เพื่อเริ่มใช้งาน"
fi
echo "============================================================"
[ -t 0 ] && [ "$(uname)" = "Darwin" ] && read -r -p "กด Enter เพื่อปิดหน้าต่าง " _
exit 0
