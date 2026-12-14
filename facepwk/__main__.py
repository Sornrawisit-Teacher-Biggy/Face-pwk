"""Run: python -m facepwk  [--port 8765] [--host 127.0.0.1] [--no-browser]"""
import argparse
import os
import sys
import threading
import time
import webbrowser


def main():
    ap = argparse.ArgumentParser(description="Face PWK intelligent")
    ap.add_argument("--host", default=os.environ.get("FACEPWK_HOST", "127.0.0.1"))
    ap.add_argument("--port", type=int, default=int(os.environ.get("FACEPWK_PORT", 8765)))
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()
    if sys.platform == "win32":
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass
    import uvicorn
    from .server import create_app

    print("=" * 60)
    print("  😊 Face PWK intelligent  ·  by BiGgy TeaCher")
    print("  โรงเรียนประสาทวิทยาคาร · กลุ่มงานบริหารทั่วไป")
    print("=" * 60)
    app = create_app()
    url = f"http://{'localhost' if a.host in ('0.0.0.0', '127.0.0.1') else a.host}:{a.port}"
    print(f"  🌐 เปิดใช้งานที่ {url}   (ปิดหน้าต่างนี้เพื่อหยุดระบบ)")
    if not a.no_browser:
        threading.Thread(target=lambda: (time.sleep(1.5), webbrowser.open(url)), daemon=True).start()
    uvicorn.run(app, host=a.host, port=a.port, log_level="warning")


if __name__ == "__main__":
    main()
