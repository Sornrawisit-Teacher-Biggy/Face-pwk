#!/usr/bin/env bash
# Face PWK intelligent - start (macOS / Linux).  Mac: double-click "start.command".
cd "$(dirname "$0")" || exit 1
needs_install=0
[ -x .venv/bin/python ] || needs_install=1
[ -n "$FACEPWK_MODELS" ] || [ -f data/models/w600k_r50.onnx ] || needs_install=1
if [ $needs_install = 1 ]; then
  echo "ยังไม่ได้ติดตั้ง - กำลังติดตั้งให้ก่อน ..."
  /bin/bash ./install.sh || exit 1
fi
.venv/bin/python -m facepwk "$@"
code=$?
if [ $code -ne 0 ] && [ -t 0 ]; then
  echo; echo "❌ โปรแกรมหยุดทำงาน (รหัส $code) - ดูข้อความด้านบน"
  read -r -p "กด Enter เพื่อปิดหน้าต่าง " _
fi
exit $code
