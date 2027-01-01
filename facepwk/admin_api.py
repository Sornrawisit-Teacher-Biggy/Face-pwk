"""Admin page (v1.8): about / version, menu manager values, data management (clean up, backup).

Registered from server.create_app() with install(app, S). Access rules live in auth.required_roles:
everything under /api/admin/ is for the admin role only.
"""
from __future__ import annotations

import io
import os
import platform
import re
import shutil
import sqlite3
import sys
import tempfile
import time
import zipfile
from datetime import datetime, timedelta

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import Response

from . import __version__
from .changelog import CHANGELOG, RELEASE_DATE
from .config import ALWAYS_VISIBLE, DATA_DIR, DEFAULTS, KIND_DEFAULTS, MODE_DEFAULTS, NAV_DEFAULTS

STARTED = time.time()
_DAY_DIR = re.compile(r"^\d{4}-\d{2}-\d{2}$")


# ---------------------------------------------------------------------- config value checks
def _txt(v, n: int) -> str:
    return re.sub(r"\s+", " ", str(v or "")).strip()[:n]


def _menu_list(value, defaults: list[dict]) -> list[dict]:
    """Keep only the built-in ids (each once), fill missing ones from the defaults, keep the order given."""
    known = {d["id"]: d for d in defaults}
    out, seen = [], set()
    for m in value if isinstance(value, list) else []:
        if not isinstance(m, dict) or m.get("id") not in known or m["id"] in seen:
            continue
        d = known[m["id"]]
        seen.add(m["id"])
        out.append({"id": d["id"], "icon": _txt(m.get("icon"), 8) or d["icon"],
                    "label": _txt(m.get("label"), 30) or d["label"],
                    "visible": True if d["id"] in ALWAYS_VISIBLE else m.get("visible", True) is not False})
    out += [{**d, "visible": True} for d in defaults if d["id"] not in seen]   # a new version adds a menu
    return out


def clean_value(key: str, value, current):
    """Check one value sent to POST /api/config. Returns the value to store or raises HTTP 400."""
    if key == "nav_menus":
        return _menu_list(value, NAV_DEFAULTS)
    if key == "scan_modes":
        modes = _menu_list(value, MODE_DEFAULTS)
        if not any(m["visible"] for m in modes):
            raise HTTPException(400, "ต้องเปิดอย่างน้อย 1 ระบบสแกน")
        return modes
    if key == "activity_kinds":
        kinds, seen = [], set()
        for k in value if isinstance(value, list) else []:
            label = _txt(k.get("label") if isinstance(k, dict) else k, 60)
            if label and label not in seen:
                seen.add(label)
                kinds.append({"icon": _txt(k.get("icon") if isinstance(k, dict) else "", 8) or "📌", "label": label})
        if not kinds:
            raise HTTPException(400, "ต้องมีประเภทกิจกรรมอย่างน้อย 1 รายการ")
        return kinds[:20]
    if key == "custom_links":
        links = []
        for k in value if isinstance(value, list) else []:
            if not isinstance(k, dict):
                continue
            url, label = _txt(k.get("url"), 500), _txt(k.get("label"), 30)
            if not label and not url:
                continue
            if not re.match(r"^https?://", url):
                raise HTTPException(400, f'ลิงก์ของเมนู "{label or url}" ต้องขึ้นต้นด้วย http:// หรือ https://')
            links.append({"icon": _txt(k.get("icon"), 8) or "🔗", "label": label or url[:30], "url": url,
                          "visible": k.get("visible", True) is not False})
        return links[:12]
    if key in ("unit_name", "room_name", "app_name"):
        return _txt(value, 80)
    # every other setting: keep the type of its default so a blank box or a typo cannot break the app
    d = DEFAULTS.get(key, current)
    try:
        if isinstance(d, bool):
            return value if isinstance(value, bool) else str(value).lower() in ("1", "true", "yes", "on")
        if isinstance(d, (int, float)) and not isinstance(d, bool):
            if value in ("", None) or (isinstance(value, float) and value != value):   # blank / NaN
                return current
            v = float(value)
            return int(round(v)) if isinstance(d, int) else v
        if isinstance(d, str):
            return str(value if value is not None else "").strip() if key != "apps_script_token" else str(value or "")
        if isinstance(d, list):
            return value if isinstance(value, list) else current
    except (TypeError, ValueError):
        raise HTTPException(400, f"ค่าของ {key} ไม่ถูกต้อง")
    return value


NUMBER_LIMITS = {"camera_width": (160, 3840), "camera_height": (120, 2160), "auto_scan_minutes": (0, 1440),
                 "entry_gap_seconds": (5, 86400), "confirm_votes": (1, 15), "voice_rate": (0.5, 2.0)}


def clamp(key: str, v):
    lo_hi = NUMBER_LIMITS.get(key)
    if lo_hi and isinstance(v, (int, float)) and not isinstance(v, bool):
        return type(v)(min(max(v, lo_hi[0]), lo_hi[1]))
    return v


# ---------------------------------------------------------------------- helpers
def _dir_size(p: str) -> tuple[int, int]:
    n = size = 0
    for root, _, files in os.walk(p):
        for f in files:
            try:
                size += os.path.getsize(os.path.join(root, f))
                n += 1
            except OSError:
                pass
    return n, size


def _count(db, sql, args=()):
    try:
        return db.q(sql, args)[0]["n"]
    except Exception:  # noqa: BLE001
        return 0


def install(app: FastAPI, S) -> None:
    snap_dir = os.path.join(DATA_DIR, "snapshots")

    @app.get("/api/admin/about")
    def about():
        try:
            import onnxruntime as ort
            ort_v = ort.__version__
        except Exception:  # noqa: BLE001
            ort_v = "-"
        import cv2
        import numpy as np
        g = S.gallery.stats()
        db_path = os.path.join(DATA_DIR, "facepwk.db")
        return {
            "version": __version__, "release_date": RELEASE_DATE,
            "changelog": [{"version": v, "date": d, "items": items} for v, d, items in CHANGELOG],
            "models": {"recognizer": S.paths.get("tag"), "rec_model": S.cfg.get("rec_model"),
                       "providers": S.pipeline.detector.session.get_providers(),
                       "second": S.pipeline.second is not None,
                       "emotion": S.pipeline.emotion_net is not None},
            "system": {"python": platform.python_version(), "os": f"{platform.system()} {platform.release()}",
                       "machine": platform.machine(), "onnxruntime": ort_v, "opencv": cv2.__version__,
                       "numpy": np.__version__, "cpu": os.cpu_count(), "data_dir": DATA_DIR,
                       "photo_dir": S.cfg.photo_dir, "uptime_s": int(time.time() - STARTED),
                       "db_mb": round(os.path.getsize(db_path) / 1e6, 1) if os.path.exists(db_path) else 0},
            "gallery": g,
        }

    @app.get("/api/admin/data")
    def data_stats():
        db = S.db
        n_snap, s_snap = _dir_size(snap_dir)
        n_face, s_face = _dir_size(os.path.join(DATA_DIR, "faces"))
        days = sorted(d for d in os.listdir(snap_dir) if _DAY_DIR.match(d)) if os.path.isdir(snap_dir) else []
        return {
            "events": _count(db, "SELECT COUNT(*) n FROM events"),
            "events_first": (db.q("SELECT MIN(day) d FROM events")[0]["d"] or ""),
            "unknowns": _count(db, "SELECT COUNT(*) n FROM unknowns"),
            "sessions": _count(db, "SELECT COUNT(*) n FROM checkin_sessions"),
            "attendance": _count(db, "SELECT COUNT(*) n FROM attendance"),
            "smiles": _count(db, "SELECT COUNT(*) n FROM smiles"),
            "outbox_sent": _count(db, "SELECT COUNT(*) n FROM outbox WHERE sent=1"),
            "snapshots": {"files": n_snap, "mb": round(s_snap / 1e6, 1), "first_day": days[0] if days else ""},
            "faces": {"files": n_face, "mb": round(s_face / 1e6, 1)},
            "persons": len(S.gallery.persons), "roster": S.roster.stats(),
        }

    @app.post("/api/admin/cleanup")
    async def cleanup(req: Request):
        """Delete old data. what: unknowns | snapshots | outbox | events; days: keep this many days."""
        b = await req.json()
        what = b.get("what")
        try:
            days = int(b.get("days", 90))
        except (TypeError, ValueError):
            raise HTTPException(400, "จำนวนวันไม่ถูกต้อง")
        if days < (0 if what == "unknowns" else 7):
            raise HTTPException(400, "ต้องเก็บข้อมูลไว้อย่างน้อย 7 วัน")
        cut = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
        db, n = S.db, 0
        if what == "unknowns":
            rows = db.q("SELECT id, snapshot FROM unknowns WHERE day<?" if days else "SELECT id, snapshot FROM unknowns",
                        (cut,) if days else ())
            for r in rows:
                _rm(snap_dir, r.get("snapshot"))
            db.x("DELETE FROM unknowns WHERE day<?" if days else "DELETE FROM unknowns", (cut,) if days else ())
            n = len(rows)
        elif what == "snapshots":
            # pictures only: the entries stay in the history, just without the small photo
            for d in os.listdir(snap_dir) if os.path.isdir(snap_dir) else []:
                if _DAY_DIR.match(d) and d < cut:
                    n += len(os.listdir(os.path.join(snap_dir, d)))
                    shutil.rmtree(os.path.join(snap_dir, d), ignore_errors=True)
            for t in ("events", "attendance", "smiles", "unknowns"):
                db.x(f"UPDATE {t} SET snapshot='' WHERE snapshot < ? AND snapshot <> ''", (cut,))  # noqa: S608
        elif what == "outbox":
            n = _count(db, "SELECT COUNT(*) n FROM outbox WHERE sent=1")
            db.x("DELETE FROM outbox WHERE sent=1")
        elif what == "events":
            n = _count(db, "SELECT COUNT(*) n FROM events WHERE day<?", (cut,))
            db.x("DELETE FROM events WHERE day<?", (cut,))
        else:
            raise HTTPException(400, "ไม่รู้จักข้อมูลที่จะล้าง")
        return {"ok": True, "deleted": n, "before": cut}

    @app.get("/api/admin/backup")
    def backup():
        """ZIP of the database, settings and roster (no photos: they stay in the photo folder)."""
        buf = io.BytesIO()
        with tempfile.TemporaryDirectory() as tmp:
            snap = os.path.join(tmp, "facepwk.db")
            src = sqlite3.connect(os.path.join(DATA_DIR, "facepwk.db"))
            dst = sqlite3.connect(snap)
            with dst:
                src.backup(dst)                 # consistent copy while the app keeps writing
            src.close()
            dst.close()
            with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
                z.write(snap, "facepwk.db")
                for f in ("config.json", "roster.json"):
                    p = os.path.join(DATA_DIR, f)
                    if os.path.exists(p):
                        z.write(p, f)
                z.writestr("README.txt", f"Face PWK intelligent v{__version__} backup {datetime.now():%Y-%m-%d %H:%M}\n"
                           "Restore: close the app, copy these files into the data folder, start the app.\n")
        fn = f"facepwk_backup_{datetime.now():%Y%m%d_%H%M}.zip"
        return Response(buf.getvalue(), media_type="application/zip",
                        headers={"Content-Disposition": f'attachment; filename="{fn}"'})

    @app.get("/api/admin/defaults")
    def defaults():
        return {"nav_menus": NAV_DEFAULTS, "scan_modes": MODE_DEFAULTS, "activity_kinds": KIND_DEFAULTS,
                "always_visible": sorted(ALWAYS_VISIBLE), "python": sys.version.split()[0]}


def _rm(base: str, rel: str | None):
    if not rel:
        return
    p = os.path.normpath(os.path.join(base, rel))
    if p.startswith(os.path.normpath(base) + os.sep) and os.path.isfile(p):
        try:
            os.remove(p)
        except OSError:
            pass
