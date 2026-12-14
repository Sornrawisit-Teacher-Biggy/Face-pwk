"""Download the face models (InsightFace buffalo packs, MIT/non-commercial research licence)."""
from __future__ import annotations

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


def missing(model_dir: str) -> list[str]:
    return [f for f in REQUIRED if not os.path.exists(os.path.join(model_dir, f))]


def model_paths(model_dir: str, rec_model: str = "accurate") -> dict:
    p = lambda f: os.path.join(model_dir, f)  # noqa: E731
    return {
        "enroll_det": p("det_10g.onnx"),
        "live_det": p("det_500m.onnx"),
        "rec": p("w600k_r50.onnx") if rec_model == "accurate" else p("w600k_mbf.onnx"),
        "tag": "r50" if rec_model == "accurate" else "mbf",
    }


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
    print("missing:", missing(MODEL_DIR) or "none")
