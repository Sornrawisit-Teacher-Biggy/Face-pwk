"""Self-check: python -m facepwk.doctor  [--camera]

Prints what this computer has (Windows / macOS / Linux), whether every library and model loads,
and how many faces per second it can recognise, so a crowd can be planned for. Run automatically
at the end of install.bat / install.sh; safe to run any time.
"""
from __future__ import annotations

import os
import platform
import sys
import time


def _ok(msg):
    print("  ✅", msg)


def _bad(msg):
    print("  ❌", msg)


def main() -> int:
    if sys.platform == "win32":
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass
    want_cam = "--camera" in sys.argv
    print("🩺 ตรวจความพร้อมของเครื่อง - Face PWK intelligent")
    osname = {"win32": "Windows", "darwin": "macOS"}.get(sys.platform, platform.system())
    ver = platform.mac_ver()[0] if sys.platform == "darwin" else platform.release()
    print(f"  ระบบ: {osname} {ver} ({platform.machine()}) · Python {platform.python_version()} · CPU {os.cpu_count()} คอร์")
    problems = 0
    try:
        import cv2
        import numpy as np
        import onnxruntime as ort
        _ok(f"ไลบรารีครบ (OpenCV {cv2.__version__}, ONNX Runtime {ort.__version__}, NumPy {np.__version__})")
    except Exception as e:  # noqa: BLE001
        _bad(f"ไลบรารีไม่ครบ: {e} - ดับเบิลคลิกตัวติดตั้งอีกครั้ง")
        return 1
    from .config import MODEL_DIR
    from .models import missing
    miss = missing(MODEL_DIR)
    if miss:
        _bad("ไม่มีไฟล์โมเดล: " + ", ".join(miss))
        return 1
    _ok("โมเดล AI ครบ")
    from . import engine as E
    try:
        rec = E.ArcFace(os.path.join(MODEL_DIR, "w600k_r50.onnx"))
        det = E.SCRFD(os.path.join(MODEL_DIR, "det_500m.onnx"), threads=2)
        _ok("โหลดโมเดลได้ · ใช้ " + ", ".join(rec.session.get_providers()))
    except Exception as e:  # noqa: BLE001
        _bad(f"โหลดโมเดลไม่ได้: {e}")
        return 1
    # speed: how many faces per second can be named (the limit for a crowd walking past)
    crops = [np.random.randint(0, 255, (112, 112, 3), np.uint8) for _ in range(8)]
    rec.embed_aligned(crops, flip=False)
    t = time.time()
    rec.embed_aligned(crops, flip=False)
    fps_rec = 8 / max(time.time() - t, 1e-6)
    from .models import SECOND_FILE
    p2, fps2 = os.path.join(MODEL_DIR, SECOND_FILE), 0.0
    if os.path.exists(p2):
        try:
            rec2 = E.ArcFace(p2)
            rec2.embed_aligned(crops, flip=False)
            t = time.time()
            rec2.embed_aligned(crops, flip=False)
            fps2 = 8 / max(time.time() - t, 1e-6)
            _ok(f"โมเดลตัวที่สอง LVFace พร้อม · ArcFace ~{fps_rec:.0f} หน้า/วินาที · LVFace ~{fps2:.0f} หน้า/วินาที"
                f" → ใช้ {'LVFace' if fps2 > fps_rec else 'ArcFace'} ดูก่อน อีกตัวช่วยตัดสินเมื่อไม่แน่ใจ")
            fps_rec = max(fps_rec, fps2)
        except Exception as e:  # noqa: BLE001
            _bad(f"โหลดโมเดลตัวที่สองไม่ได้ ({e}) - ระบบใช้โมเดลหลักตัวเดียวแทน")
    else:
        print("  ℹ️ ยังไม่มีโมเดลตัวที่สอง (LVFace) - โปรแกรมจะดาวน์โหลดให้เองเมื่อต่ออินเทอร์เน็ต")
    frame = np.random.randint(0, 255, (720, 1280, 3), np.uint8)
    det.detect(frame, 640)
    t = time.time()
    for _ in range(5):
        det.detect(frame, 640)
    det_ms = (time.time() - t) / 5 * 1000
    per_person = 3 / fps_rec * 1.25             # ~3 recognitions per person, +25% landmark refinement
    print(f"  ⚡ ตรวจจับใบหน้า {det_ms:.0f} ms/ภาพ · จดจำได้ ~{fps_rec:.0f} หน้า/วินาที")
    print(f"     → คนเดินผ่านกล้อง: ระบบเรียกชื่อได้ราว {1 / per_person:.1f} คน/วินาที"
          f" (50 คนใช้เวลาประมาณ {50 * per_person:.0f} วินาที ถ้าเดินเรียงกันไม่บังหน้ากัน)")
    if fps_rec < 6:
        print("     💡 เครื่องนี้ค่อนข้างช้า: ให้นักเรียนเดินช้าลง/ทีละแถว หรือเลือกโมเดล ⚡ เร็ว")
    if want_cam:
        src = 0
        cap = cv2.VideoCapture(src, cv2.CAP_DSHOW) if os.name == "nt" else cv2.VideoCapture(src)
        ok = cap.isOpened() and cap.read()[0]
        cap.release()
        if ok:
            _ok("เปิดกล้องได้")
        else:
            problems += 1
            hint = (" - Mac: System Settings → Privacy & Security → Camera → อนุญาต Terminal"
                    if sys.platform == "darwin" else " - ปิดโปรแกรมอื่นที่ใช้กล้อง (Zoom, Line) แล้วลองใหม่")
            _bad("เปิดกล้อง 0 ไม่ได้" + hint)
    print("  🎉 พร้อมใช้งาน" if not problems else "  ⚠️ มีบางอย่างต้องแก้ (ดูด้านบน)")
    return 0 if not problems else 2


if __name__ == "__main__":
    raise SystemExit(main())
