"""Download the face models (InsightFace buffalo packs, MIT/non-commercial research licence)."""
from __future__ import annotations

import hashlib
import os
import sys
import zipfile

import requests

PACKS = {
    "buffalo_l": ("https://github.com/deepinsight/insightface/releases/download/v0.7/buffalo_l.zip",
                  ["det_10g.onnx", "w600k_r50.onnx"]),
    "buffalo_s": ("https://github.com/deepinsight/insightface/releases/download/v0.7/buffalo_s.zip",
                  ["det_500m.onnx", "w600k_mbf.onnx"]),
}
REQUIRED = ["det_10g.onnx", "w600k_r50.onnx", "det_500m.onnx", "w600k_mbf.onnx"]

# Facial-expression model: HSEmotion EfficientNet-B0 (AffectNet), Apache-2.0,
# https://github.com/av-savchenko/face-emotion-recognition
EMOTION_FILE = "enet_b0_8_va_mtl.onnx"
EMOTION_URL = ("https://raw.githubusercontent.com/av-savchenko/face-emotion-recognition/main/"
               "models/affectnet_emotions/onnx/enet_b0_8_va_mtl.onnx")

# Second recognition model that works together with ArcFace: LVFace-S (ByteDance, ICCV 2025),
# https://huggingface.co/bytedance-research/LVFace
SECOND_FILE = "LVFace-S_Glint360K.onnx"
SECOND_URL = ("https://huggingface.co/bytedance-research/LVFace/resolve/main/"
              "LVFace-S_Glint360K/LVFace-S_Glint360K.onnx")
SECOND_SHA256 = "cd09f27c82ce0a3633fb8b1966d779a7171b23aa4f14ca0de6edf9677573d119"


def missing(model_dir: str) -> list[str]:
    return [f for f in REQUIRED if not os.path.exists(os.path.join(model_dir, f))]


def model_paths(model_dir: str, rec_model: str = "accurate") -> dict:
    p = lambda f: os.path.join(model_dir, f)  # noqa: E731
    return {
        "enroll_det": p("det_10g.onnx"),
        "live_det": p("det_500m.onnx"),
        "rec": p("w600k_r50.onnx") if rec_model == "accurate" else p("w600k_mbf.onnx"),
        "rec2": p(SECOND_FILE) if rec_model == "accurate" else "",
        "tag": "r50" if rec_model == "accurate" else "mbf",
        "emotion": p(EMOTION_FILE),
    }


def download_emotion(model_dir: str, log=print) -> bool:
    """Optional model - the app still works without it (no mood display)."""
    dst = os.path.join(model_dir, EMOTION_FILE)
    if os.path.exists(dst):
        return True
    os.makedirs(model_dir, exist_ok=True)
    log("⬇️  กำลังดาวน์โหลดโมเดลวิเคราะห์อารมณ์ (16 MB) ...")
    try:
        with requests.get(EMOTION_URL, stream=True, timeout=60) as r:
            r.raise_for_status()
            with open(dst + ".part", "wb") as fh:
                for chunk in r.iter_content(1 << 20):
                    fh.write(chunk)
        if os.path.getsize(dst + ".part") < 1_000_000:
            raise RuntimeError("ไฟล์ไม่สมบูรณ์")
        os.replace(dst + ".part", dst)
        log("✅ โมเดลวิเคราะห์อารมณ์พร้อมใช้งาน")
        return True
    except Exception as e:  # noqa: BLE001
        log(f"⚠️ ดาวน์โหลดโมเดลอารมณ์ไม่สำเร็จ ({e}) - ระบบยังใช้งานได้ แต่จะไม่แสดงอารมณ์")
        return False


def download_second(model_dir: str, log=print) -> bool:
    """Optional model - without it recognition works with ArcFace alone, as before."""
    dst = os.path.join(model_dir, SECOND_FILE)
    if os.path.exists(dst):
        return True
    os.makedirs(model_dir, exist_ok=True)
    log("⬇️  กำลังดาวน์โหลดโมเดลจดจำตัวที่สอง LVFace (304 MB) ...")
    part = f"{dst}.{os.getpid()}.part"
    try:
        digest = hashlib.sha256()
        with requests.get(SECOND_URL, stream=True, timeout=60) as r:
            r.raise_for_status()
            with open(part, "wb") as fh:
                for chunk in r.iter_content(1 << 20):
                    fh.write(chunk)
                    digest.update(chunk)
        if digest.hexdigest() != SECOND_SHA256:
            raise RuntimeError("ไฟล์ไม่สมบูรณ์")
        os.replace(part, dst)
        log("✅ โมเดลตัวที่สองพร้อมใช้งาน")
        return True
    except Exception as e:  # noqa: BLE001
        if os.path.exists(part):
            os.remove(part)
        log(f"⚠️ ดาวน์โหลดโมเดลตัวที่สองไม่สำเร็จ ({e}) - ระบบยังใช้งานได้ด้วยโมเดลหลัก และจะลองใหม่เมื่อเปิดโปรแกรมครั้งหน้า")
        return False


def download(model_dir: str, log=print) -> None:
    os.makedirs(model_dir, exist_ok=True)
    for name, (url, wanted) in PACKS.items():
        if all(os.path.exists(os.path.join(model_dir, w)) for w in wanted):
            continue
        zpath = os.path.join(model_dir, name + ".zip")
        log(f"⬇️  กำลังดาวน์โหลดโมเดล {name} ...")
        with requests.get(url, stream=True, timeout=60) as r:
            r.raise_for_status()
            total = int(r.headers.get("content-length", 0))
            got = 0
            with open(zpath + ".part", "wb") as fh:
                for chunk in r.iter_content(1 << 20):
                    fh.write(chunk)
                    got += len(chunk)
                    if total:
                        sys.stdout.write(f"\r   {got / 1e6:6.1f} / {total / 1e6:.1f} MB")
                        sys.stdout.flush()
            print()
        os.replace(zpath + ".part", zpath)
        with zipfile.ZipFile(zpath) as z:
            for info in z.infolist():
                base = os.path.basename(info.filename)
                if base in wanted:
                    with z.open(info) as src, open(os.path.join(model_dir, base), "wb") as dst:
                        dst.write(src.read())
        os.remove(zpath)
        log(f"✅ {name} พร้อมใช้งาน")


if __name__ == "__main__":
    from .config import MODEL_DIR
    download(MODEL_DIR)
    download_emotion(MODEL_DIR)
    download_second(MODEL_DIR)
    print("missing:", missing(MODEL_DIR) or "none")
