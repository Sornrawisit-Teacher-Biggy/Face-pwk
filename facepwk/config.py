"""App configuration stored in data/config.json."""
from __future__ import annotations

import json
import os
import threading

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.environ.get("FACEPWK_DATA", os.path.join(ROOT, "data"))
MODEL_DIR = os.environ.get("FACEPWK_MODELS", os.path.join(DATA_DIR, "models"))
DEFAULT_PHOTO_DIR = os.path.join(ROOT, "staff_photos")

DEFAULTS = {
    "app_name": "Face PWK intelligent",
    "room_name": "ห้องกลุ่มงานบริหารทั่วไป",
    # --- staff photos: always read from a folder on this PC (master copy)
    "local_folder": "",                  # "" = <app>/staff_photos
    "auto_scan_minutes": 10,             # re-check the folder for new/changed photos (no download)
    # --- Google Drive (optional, only to IMPORT photos into the local folder) / Sheet
    "import_mode": "public",             # public | apps_script
    "drive_folder": "https://drive.google.com/drive/folders/1oQK9OuNovBTjzF1aJMWrm3NelRjfAy7O",
    "apps_script_url": "",
    "apps_script_token": "",
    "sheet_url": "https://docs.google.com/spreadsheets/d/1sBMJDCqw2HdcyJsuw-vH6yY55z4aJJekEvrHWK_CmE4/edit",
    "sheet_logging": True,
    # --- students (v1.4): photos are imported into <photo folder>/นักเรียน/ม.1/ม.1-2/...
    "student_drive_folder": "",          # Drive folder: ม.1 .. ม.6 / ม.1-1 .. / "ด.ญ.ชื่อ นามสกุล.jpg"
    # --- roster: Google Sheet / Excel links with names, classes, subject groups, positions
    "roster_urls": [],                   # list of links (shared as "anyone with the link")
    # --- scan mode menu
    "scan_mode": "room",                 # activity (check-in) | room (who came in, spoken) | smile
    "activity_det_size": 640,            # crowd: look at the frame in more detail
    "activity_min_face": 28,             # crowd: accept smaller (farther) faces
    "activity_auto_detail": True,        # raise detection detail up to 1280 when this PC is fast enough
    "activity_min_sharpness": 10.0,      # crowd: people walking past are slightly motion-blurred
    "activity_voice": False,             # say each name while checking in (off: a crowd is noisy)
    "smile_threshold": 0.5,              # how sure the model must be that the person smiles
    # --- camera
    "camera_mode": "server",             # server (OpenCV on this PC) | browser (webcam in the page)
    "camera_source": "0",                # webcam index or rtsp/http url
    "camera_width": 1280,
    "camera_height": 720,
    "camera_hd": True,                   # use Full HD when the camera supports it (falls back by itself)
    "mirror": True,
    # --- recognition
    "rec_model": "accurate",             # accurate (ArcFace R50) | fast (MobileFaceNet)
    "det_size": 480,
    "det_thresh": 0.55,
    "match_threshold": 0.40,             # cosine similarity to accept a match
    "unknown_threshold": 0.28,           # below this the face is treated as a stranger
    "auto_threshold": True,              # raise the threshold a little when thousands are enrolled
    "margin": 0.04,                      # best person must beat the 2nd best by this much
    "confirm_votes": 3,                  # consistent matches required before confirming
    "min_face": 56,                      # px, ignore smaller faces for recognition
    "min_sharpness": 25.0,
    "emotion": True,                     # show mood (smiling / sad / stressed ...) while verifying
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
        # v1.0 -> v1.1: Drive is no longer the live source
        old = self.pop("drive_mode", None)
        if old == "apps_script":
            self["import_mode"] = "apps_script"
        self.pop("auto_sync_minutes", None)
        # v1.7: config.json stores every value, so an old default has to be moved on explicitly
        if int(self.get("config_version") or 0) < 17:
            if self.get("activity_min_face") == 40:
                self["activity_min_face"] = DEFAULTS["activity_min_face"]
            self["config_version"] = 17

    @property
    def photo_dir(self) -> str:
        p = str(self.get("local_folder") or "").strip().strip('"')
        return os.path.abspath(os.path.expanduser(p)) if p else DEFAULT_PHOTO_DIR

    def save(self):
        with _lock:
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(dict(self), fh, ensure_ascii=False, indent=2)
            os.replace(tmp, self.path)

    def public(self) -> dict:
        d = dict(self)
        d["photo_dir"] = self.photo_dir
        if d.get("apps_script_token"):
            d["apps_script_token"] = "••••" + d["apps_script_token"][-4:]
        return d
