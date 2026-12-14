"""App configuration stored in data/config.json."""
from __future__ import annotations

import json
import os
import threading

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.environ.get("FACEPWK_DATA", os.path.join(ROOT, "data"))
MODEL_DIR = os.environ.get("FACEPWK_MODELS", os.path.join(DATA_DIR, "models"))

DEFAULTS = {
    "app_name": "Face PWK intelligent",
    "room_name": "ห้องกลุ่มงานบริหารทั่วไป",
    # --- Google Drive / Sheet
    "drive_mode": "public",              # public | apps_script | local
    "drive_folder": "https://drive.google.com/drive/folders/1oQK9OuNovBTjzF1aJMWrm3NelRjfAy7O",
    "local_folder": "",
    "apps_script_url": "",
    "apps_script_token": "",
    "sheet_url": "https://docs.google.com/spreadsheets/d/1sBMJDCqw2HdcyJsuw-vH6yY55z4aJJekEvrHWK_CmE4/edit",
    "sheet_logging": True,
    "auto_sync_minutes": 0,              # 0 = manual only
    # --- camera
    "camera_mode": "server",             # server (OpenCV on this PC) | browser (webcam in the page)
    "camera_source": "0",                # webcam index or rtsp/http url
    "camera_width": 1280,
    "camera_height": 720,
    "mirror": True,
    # --- recognition
    "rec_model": "accurate",             # accurate (ArcFace R50) | fast (MobileFaceNet)
    "det_size": 480,
    "det_thresh": 0.55,
    "match_threshold": 0.40,             # cosine similarity to accept a match
    "unknown_threshold": 0.28,           # below this the face is treated as a stranger
    "margin": 0.04,                      # best person must beat the 2nd best by this much
    "confirm_votes": 3,                  # consistent matches required before confirming
    "min_face": 56,                      # px, ignore smaller faces for recognition
    "min_sharpness": 25.0,
    "entry_gap_seconds": 120,            # person must be absent this long before a new entry counts
    "adaptive_learning": True,
    "save_unknowns": True,
    "entry_zone": [0.0, 0.0, 1.0, 1.0],  # normalised x1,y1,x2,y2 region where entries are counted
    # --- UX
    "voice": True,
    "voice_rate": 1.0,
    "sound": True,
    "confetti": True,
    "theme": "light",
    "kiosk_pin": "",
}

_lock = threading.Lock()


class Config(dict):
    path = os.path.join(DATA_DIR, "config.json")

    def __init__(self):
        super().__init__(DEFAULTS)
        os.makedirs(DATA_DIR, exist_ok=True)
        if os.path.exists(self.path):
            try:
                with open(self.path, encoding="utf-8") as fh:
                    self.update(json.load(fh))
            except Exception as e:  # noqa: BLE001
                print("[config] cannot read config.json:", e)

    def save(self):
        with _lock:
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(dict(self), fh, ensure_ascii=False, indent=2)
            os.replace(tmp, self.path)

    def public(self) -> dict:
        d = dict(self)
        if d.get("apps_script_token"):
            d["apps_script_token"] = "••••" + d["apps_script_token"][-4:]
        return d
