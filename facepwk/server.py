"""FastAPI web server: serves the UI and the JSON/WebSocket API."""
from __future__ import annotations

import asyncio
import base64
import csv
import io
import json
import os
import queue
import subprocess
import sys
import threading
import time
from datetime import datetime

import cv2
import numpy as np
from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse, Response
from fastapi.staticfiles import StaticFiles

from . import __version__
from . import admin_api, auth
from .config import DATA_DIR, MODEL_DIR, Config
from .db import DB
from .changelog import RELEASE_DATE
from .drive_sync import (IMAGE_EXT, PhotoCache, ensure_photo_dir, has_photos, import_to_local,
                         make_drive_source, migrate_cache, parse_person, safe_name, scan_local)
from .engine import SCRFD, ArcFace, FaceEngine
from .gallery import Gallery
from .models import download_emotion, download_second, missing, model_paths
from .recognizer import CameraLoop, EventBus, Pipeline
from .roster import Roster, download_sheet, name_key, norm_class, parse_file
from .sheets import SheetLogger

def _jdefault(o):
    if isinstance(o, np.generic):
        return o.item()
    if isinstance(o, np.ndarray):
        return o.tolist()
    return str(o)


STUDENT_DIR = "นักเรียน"          # sub-folder of the photo folder for student photos
STATIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")


class EnrollEngine(FaceEngine):
    """Accurate detector for photos + the currently selected recogniser."""

    def __init__(self, det_path, rec: ArcFace, second: ArcFace | None = None):
        self.detector = SCRFD(det_path)
        self.recognizer, self.second = rec, second
        self.det_size = 640
        self.providers = self.detector.session.get_providers()


class AppState:
    def __init__(self):
        self.cfg = Config()
        os.makedirs(DATA_DIR, exist_ok=True)
        self.db = DB(os.path.join(DATA_DIR, "facepwk.db"))
        self.bus = EventBus()
        self.cache = PhotoCache(os.path.join(DATA_DIR, "photos"))
        self.sheet = SheetLogger(self.cfg, self.db)
        self.sync_state = {"running": False, "phase": "idle", "done": 0, "total": 0,
                           "message": "", "result": None, "started": None, "finished": None}
        self.enroll_state = {"running": False}
        miss = missing(MODEL_DIR)
        if miss:
            raise SystemExit("❌ ยังไม่มีไฟล์โมเดล: " + ", ".join(miss) +
                             "\n   กรุณารัน install.bat (Windows) หรือ: python -m facepwk.models")
        self.paths = model_paths(MODEL_DIR, self.cfg["rec_model"])
        self.roster = Roster(DATA_DIR)
        self.gallery = Gallery(DATA_DIR, self.paths["tag"])
        self.gallery.roster = self.roster
        if self.roster.records:
            self.gallery.refresh_roster()
        self.pipeline = Pipeline(self.cfg, self.gallery, self.db, self.paths, DATA_DIR, self.bus,
                                 on_entry=self.sheet.log_entry)
        self.enroll_engine = EnrollEngine(self.paths["enroll_det"], self.pipeline.recognizer, self.pipeline.second)
        self.camera = CameraLoop(self.pipeline, self.cfg)
        if self.cfg["camera_mode"] == "server":
            self.camera.start()
        ensure_photo_dir(self.cfg.photo_dir)
        self._second_lock = threading.Lock()
        self._scan_sig = None
        self._rescan = False
        threading.Thread(target=self._auto_scan_loop, daemon=True).start()
        if self.pipeline.emotion_net is None:
            threading.Thread(target=self._fetch_emotion_model, daemon=True).start()
        if self.pipeline.second is None:
            threading.Thread(target=self._load_second_model, daemon=True).start()

    def _fetch_emotion_model(self):
        if download_emotion(MODEL_DIR):
            self.pipeline.load_emotion(self.paths["emotion"])

    def _load_second_model(self):
        """Download (first time) and switch on the second recognition model, then let the scan
        analyse the photos with it in the background. Recognition keeps running meanwhile."""
        with self._second_lock:              # switched on and off quickly: one change at a time
            if self.cfg["rec_model"] != "accurate" or not self.cfg.get("second_model", True):
                self.pipeline.load_second(None)
            elif download_second(MODEL_DIR):
                self.pipeline.load_second(self.paths.get("rec2"))
            self.enroll_engine.second = self.pipeline.second
        if self.pipeline.second is not None:
            self.start_sync(download=False)

    # ------------------------------------------------------------------ sync job
    def _progress(self, **kw):
        self.sync_state.update(kw)
        self.bus.emit({"type": "sync", **{k: v for k, v in self.sync_state.items() if k != "result"}})

    def start_sync(self, download=True) -> bool:
        if self.sync_state["running"]:
            if not download:
                self._rescan = True     # e.g. a photo uploaded mid-scan: scan again afterwards
            return False
        self.sync_state.update(running=True, phase="start", done=0, total=0, result=None,
                               message="🚀 เริ่มตรวจรูปบุคลากร ...", started=time.time())
        threading.Thread(target=self._sync_job, args=(download,), daemon=True).start()
        return True

    def _sync_job(self, download):
        """download=True: first import new/changed photos from Google Drive into the local folder.
        Then always: scan the local folder and analyse only new/changed photos."""
        res = {}
        root = self.cfg.photo_dir
        try:
            ensure_photo_dir(root)
            if not has_photos(root) and self.cache.items():       # upgrade from v1.0
                self._progress(phase="list", message="📦 ย้ายรูปที่เคยดาวน์โหลดไว้เข้าโฟลเดอร์ในเครื่อง ...")
                self.gallery.rekey(migrate_cache(self.cache, root))
            if download and download != "students":
                imp = import_to_local(make_drive_source(self.cfg), root, self._progress, old_cache=self.cache)
                self.gallery.rekey(imp.pop("moved", {}))
                res["import"] = imp
            if download and self.cfg.get("student_drive_folder"):
                # students go to their own sub-folder; the class comes from the Drive folders (ม.1-2)
                src = make_drive_source({**self.cfg, "drive_folder": self.cfg["student_drive_folder"]})
                imp = import_to_local(src, os.path.join(root, STUDENT_DIR), self._progress)
                imp.pop("moved", None)
                res["import_students"] = imp
            elif download == "students":
                raise RuntimeError("ยังไม่ได้ใส่ลิงก์โฟลเดอร์รูปนักเรียนบน Google Drive")
            self._progress(phase="list", message="📂 กำลังสแกนโฟลเดอร์รูปในเครื่อง ...")
            items = scan_local(root)
            self._scan_sig = self._signature(items)
            en = res["enroll"] = self.gallery.enroll_from_cache(self.enroll_engine, items, self._progress)
            if self.sheet.enabled and (en.get("changed") or download):
                try:
                    self.sheet.push_roster(self.gallery.persons)
                except Exception as ex:  # noqa: BLE001
                    res["roster_error"] = str(ex)
            if en.get("unread"):
                self._scan_sig = None            # some files were busy: look again next round
            extra = ""
            n_imp = sum(res[k]["imported"] for k in ("import", "import_students") if k in res)
            if "import" in res or "import_students" in res:
                extra = f" · นำเข้าจาก Drive ใหม่ {n_imp} รูป"
                n_err = sum(len(res[k]["errors"]) for k in ("import", "import_students") if k in res)
                if n_err:
                    extra += f" · ⚠️ โหลดไม่สำเร็จ {n_err} รูป (กดนำเข้าอีกครั้งเพื่อโหลดเฉพาะที่ขาด)"
            msg = (f"✅ เสร็จ · รูป {len(items)} · วิเคราะห์ใหม่ {en['processed']} · "
                   f"ใช้ผลเดิม {len(items) - en['processed']}{extra} · ในระบบ {len(self.gallery.persons)} คน")
            self._progress(phase="done", message=msg)
        except Exception as e:  # noqa: BLE001
            res["error"] = str(e)
            self._progress(phase="error", message=f"❌ {e}")
        finally:
            self.sync_state.update(running=False, result=res, finished=time.time())
            self.bus.emit({"type": "sync", "phase": self.sync_state["phase"], "running": False,
                           "message": self.sync_state["message"], "result": res})
            if self._rescan:
                self._rescan = False
                self.start_sync(download=False)

    @staticmethod
    def _signature(items) -> int:
        return hash(tuple(sorted((it["id"], it["key"]) for it in items)))

    def _auto_scan_loop(self):
        """Start-up scan, then a cheap file-list check every N minutes; analyse only on change."""
        time.sleep(2)
        self.start_sync(download=False)
        while True:
            time.sleep(30)
            try:
                self.gallery.flush()
            except OSError as e:
                print("[gallery] save failed:", e)
            m = float(self.cfg.get("auto_scan_minutes") or 0)
            last = self.sync_state.get("finished") or 0
            if m <= 0 or time.time() - last < m * 60 or self.sync_state["running"]:
                continue
            try:
                sig = self._signature(scan_local(self.cfg.photo_dir))
            except Exception:  # noqa: BLE001
                continue
            if sig != self._scan_sig:
                self.start_sync(download=False)
            else:
                self.sync_state["finished"] = time.time()

    def switch_model(self, rec_model: str):
        self.paths = model_paths(MODEL_DIR, rec_model)
        self.pipeline.set_recognizer(self.paths["rec"])
        self.enroll_engine.recognizer, self.enroll_engine.second = self.pipeline.recognizer, None
        self.gallery.model_tag = self.paths["tag"]
        self.gallery.load()
        self.start_sync(download=False)
        threading.Thread(target=self._load_second_model, daemon=True).start()

    def persons_list(self) -> list[dict]:
        today = datetime.now().strftime("%Y-%m-%d")
        tc = {r["pid"]: r for r in self.db.counts_by_person(day=today)}
        tot = {r["pid"]: r for r in self.db.counts_by_person()}
        out = []
        for pid, p in self.gallery.persons.items():
            d = dict(p)
            d["today"] = tc.get(pid, {}).get("n", 0)
            d["total"] = tot.get(pid, {}).get("n", 0)
            d["last"] = tot.get(pid, {}).get("last")
            out.append(d)
        return out


def create_app() -> FastAPI:
    app = FastAPI(title="Face PWK intelligent", version=__version__)
    S = AppState()
    app.state.S = S
    A = auth.install(app, os.path.join(DATA_DIR, "facepwk.db"))  # PWK Admin Standard
    admin_api.install(app, S)                                     # about / menus / data management (v1.8)
    app.mount("/static", StaticFiles(directory=STATIC), name="static")

    @app.get("/", response_class=HTMLResponse)
    def index():
        with open(os.path.join(STATIC, "index.html"), encoding="utf-8") as fh:
            return fh.read()

    @app.get("/faces/{fn}")
    def faces(fn: str):
        p = os.path.join(DATA_DIR, "faces", os.path.basename(fn))
        if not os.path.exists(p):
            raise HTTPException(404)
        return FileResponse(p, headers={"Cache-Control": "max-age=3600"})

    @app.get("/snapshots/{day}/{fn}")
    def snapshots(day: str, fn: str):
        p = os.path.join(DATA_DIR, "snapshots", os.path.basename(day), os.path.basename(fn))
        if not os.path.exists(p):
            raise HTTPException(404)
        return FileResponse(p, headers={"Cache-Control": "max-age=86400"})

    # ------------------------------------------------------------------ status / config
    @app.get("/api/status")
    def status():
        return {"version": __version__, "release_date": RELEASE_DATE, "config": S.cfg.public(), "gallery": S.gallery.stats(),
                "providers": S.pipeline.detector.session.get_providers(),
                "model": S.paths["tag"], "sync": {k: v for k, v in S.sync_state.items()},
                "camera": {"running": S.camera.running, "error": S.camera.error,
                           "mode": S.cfg["camera_mode"]},
                "sheet": S.sheet.status(), "paused": S.pipeline.paused,
                "perf": {"fps": round(S.pipeline.fps, 1), "det_ms": round(S.pipeline.det_ms, 1),
                         "rec_ms": round(S.pipeline.rec_ms, 1), "emo_ms": round(S.pipeline.emo_ms, 1)},
                "second": {"on": S.pipeline.second is not None, "first": S.pipeline.second_first,
                           "asked": S.pipeline.second_runs, "served": S.pipeline.served},
                "emotion_ready": S.pipeline.emotion_net is not None}

    @app.post("/api/config")
    async def set_config(req: Request):
        body = await req.json()
        if set(body) - {"theme"}:          # เปลี่ยนธีมได้ทุกคน (หน้า Kiosk) ตั้งค่าอื่นเฉพาะผู้ดูแลระบบ
            A.require(req, ("admin",))
        old = dict(S.cfg)
        clean = {}
        for k, v in body.items():
            if k not in S.cfg or k in ("photo_dir", "config_version"):
                continue
            if k == "apps_script_token" and isinstance(v, str) and v.startswith("••••"):
                continue
            clean[k] = admin_api.clamp(k, admin_api.clean_value(k, v, S.cfg.get(k)))
        if "scan_mode" in clean and clean["scan_mode"] not in Pipeline.MODES:
            clean.pop("scan_mode")
        S.cfg.update(clean)                  # all values checked first: one bad value changes nothing
        vis = [m["id"] for m in S.cfg.public()["scan_modes"] if m["visible"]]
        if S.cfg.get("scan_mode") not in vis:          # the admin hid the mode that is running
            S.cfg["scan_mode"] = vis[0]
            S.bus.emit({"type": "mode", "mode": vis[0]})
        S.cfg.save()
        cam_keys = ("camera_mode", "camera_source", "camera_width", "camera_height")
        if any(old.get(k) != S.cfg.get(k) for k in cam_keys):
            S.camera.stop()
            if S.cfg["camera_mode"] == "server":
                S.camera.start()
        if old.get("rec_model") != S.cfg["rec_model"]:
            S.switch_model(S.cfg["rec_model"])
        elif old.get("second_model") != S.cfg.get("second_model"):
            threading.Thread(target=S._load_second_model, daemon=True).start()
        elif old.get("local_folder") != S.cfg.get("local_folder"):
            ensure_photo_dir(S.cfg.photo_dir)
            S.start_sync(download=False)
        return {"ok": True, "config": S.cfg.public()}

    # ------------------------------------------------------------------ sync
    @app.post("/api/sync")
    def sync(download: bool = True):
        if not S.start_sync(download):
            return {"ok": False, "message": "กำลังซิงก์อยู่แล้ว"}
        return {"ok": True}

    @app.post("/api/sync/students")
    def sync_students():
        if not S.cfg.get("student_drive_folder"):
            raise HTTPException(400, "ยังไม่ได้ใส่ลิงก์โฟลเดอร์รูปนักเรียนบน Google Drive")
        if not S.start_sync("students"):
            return {"ok": False, "message": "กำลังซิงก์อยู่แล้ว"}
        return {"ok": True}

    # ------------------------------------------------------------------ roster (names, classes, groups)
    def _roster_done(res):
        S.gallery.refresh_roster()
        S.bus.emit({"type": "roster", **S.roster.stats()})
        return {"ok": True, **res, "stats": S.roster.stats(), "linked": _linked()}

    def _linked():
        ps = S.gallery.persons.values()
        return {"persons": len(S.gallery.persons), "in_roster": sum(1 for p in ps if p.get("in_roster")),
                "students": sum(1 for p in ps if p.get("role") == "student")}

    @app.get("/api/roster")
    def roster_info():
        missing = [p["name"] for p in S.gallery.persons.values() if not p.get("in_roster")][:300]
        return {"stats": S.roster.stats(), "classes": S.roster.classes(), "linked": _linked(),
                "not_in_roster": missing, "urls": S.cfg.get("roster_urls") or []}

    @app.post("/api/roster/import")
    async def roster_import(req: Request):
        """Download the linked Google Sheets / Excel files and merge them."""
        body = await req.json()
        urls = [u.strip() for u in (body.get("urls") or S.cfg.get("roster_urls") or []) if u and u.strip()]
        if not urls:
            raise HTTPException(400, "ยังไม่ได้ใส่ลิงก์รายชื่อ")
        S.cfg["roster_urls"] = urls
        S.cfg.save()
        total, errors = {"students": 0, "staff": 0}, []
        for u in urls:
            try:
                data = await asyncio.to_thread(download_sheet, u)
                r = S.roster.merge(parse_file(data, u), u)
                total["students"] += r["students"]
                total["staff"] += r["staff"]
            except Exception as e:  # noqa: BLE001
                errors.append(f"{u[:60]}… : {e}")
        if errors and not (total["students"] or total["staff"]):
            raise HTTPException(400, " | ".join(errors))
        return _roster_done({**total, "errors": errors})

    @app.post("/api/roster/upload")
    async def roster_upload(req: Request, filename: str = "roster.xlsx"):
        """Upload an .xlsx / .csv (for lists that are not shared publicly)."""
        data = await req.body()
        if not data:
            raise HTTPException(400, "ไม่มีไฟล์")
        try:
            recs = parse_file(data, filename)
        except Exception as e:  # noqa: BLE001
            raise HTTPException(400, f"อ่านไฟล์ไม่ได้: {e}")
        if not recs:
            raise HTTPException(400, "ไม่พบตารางรายชื่อ (ต้องมีหัวคอลัมน์ 'ชื่อ-นามสกุล')")
        r = S.roster.merge(recs, "upload:" + os.path.basename(filename))
        return _roster_done(r)

    @app.post("/api/roster/clear")
    def roster_clear():
        S.roster.clear()
        return _roster_done({})

    # ------------------------------------------------------------------ scan mode menu
    @app.post("/api/mode")
    async def set_mode(req: Request):
        mode = (await req.json()).get("mode")
        if mode not in Pipeline.MODES:
            raise HTTPException(400, "โหมดไม่ถูกต้อง")
        if not any(m["id"] == mode and m["visible"] for m in S.cfg.public()["scan_modes"]):
            raise HTTPException(400, "ผู้ดูแลระบบปิดระบบนี้ไว้")
        S.cfg["scan_mode"] = mode
        S.cfg.save()
        S.bus.emit({"type": "mode", "mode": mode})
        return {"ok": True, "mode": mode}

    def _session_view(ses):
        if not ses:
            return None
        att = S.db.attendance(ses["id"])
        got = {a["pid"] for a in att}
        expected, absent = [], []
        if ses.get("classes"):
            by_key = {}
            for pid, p in S.gallery.persons.items():
                if p.get("role") == "student" and p.get("klass"):
                    by_key[(name_key(p["name"]), p["klass"])] = pid
            for r in S.roster.students_in(ses["classes"]):
                k = name_key(r["name"])
                pid = by_key.get((k, r["class"]))
                row = {"name": r["name"], "klass": r["class"], "no": r.get("no", ""),
                       "pid": pid or f"roster:{k}#{r['class']}",      # no photo yet: can still be ticked by hand
                       "has_face": pid is not None, "thumb": S.gallery.persons.get(pid or "", {}).get("thumb")}
                expected.append(row)
                if row["pid"] not in got:
                    absent.append(row)
        th = {pid: p.get("thumb") for pid, p in S.gallery.persons.items()}
        for a in att:
            a["thumb"] = th.get(a["pid"])
        return {**ses, "attendance": att, "expected": len(expected), "absent": absent}

    @app.get("/api/session")
    def session_now():
        return {"session": _session_view(S.pipeline.session), "classes": S.roster.classes()}

    @app.post("/api/session/start")
    async def session_start(req: Request):
        b = await req.json()
        classes = [norm_class(c) for c in (b.get("classes") or []) if str(c).strip()]
        ses = S.db.start_session(str(b.get("kind") or "กิจกรรม")[:60], str(b.get("title") or "")[:120], classes)
        S.pipeline.set_session(ses)
        if S.cfg.get("scan_mode") != "activity":
            S.cfg["scan_mode"] = "activity"
            S.cfg.save()
            S.bus.emit({"type": "mode", "mode": "activity"})
        S.bus.emit({"type": "session", "session": ses})
        return {"ok": True, "session": _session_view(ses)}

    @app.post("/api/session/stop")
    def session_stop():
        ses = S.pipeline.session
        if ses:
            S.db.end_session(ses["id"])
        S.pipeline.set_session(None)
        S.bus.emit({"type": "session", "session": None})
        return {"ok": True, "session": _session_view(S.db.session(ses["id"])) if ses else None}

    @app.post("/api/session/manual")
    async def session_manual(req: Request):
        b = await req.json()
        ses = S.pipeline.session
        if not ses:
            raise HTTPException(400, "ยังไม่ได้เริ่มเช็คชื่อ")
        pid = b.get("pid")
        if b.get("remove"):
            S.db.unmark(ses["id"], pid)
        else:
            p = S.gallery.persons.get(pid or "", {})
            name = p.get("name") or b.get("name") or pid
            S.db.mark_present(ses["id"], pid or name, name, p.get("role", "student"),
                              p.get("klass") or b.get("klass", ""), p.get("no") or b.get("no", ""),
                              p.get("dept", ""), manual=True)
        return {"ok": True, "session": _session_view(S.pipeline.session)}

    @app.get("/api/sessions")
    def sessions_list():
        return S.db.sessions()

    @app.get("/api/sessions/{sid}")
    def session_detail(sid: int):
        ses = S.db.session(sid)
        if not ses:
            raise HTTPException(404)
        return _session_view(ses)

    @app.delete("/api/sessions/{sid}")
    def session_delete(sid: int):
        if S.pipeline.session and S.pipeline.session["id"] == sid:
            S.pipeline.set_session(None)
        S.db.delete_session(sid)
        return {"ok": True}

    @app.get("/api/sessions/{sid}/export.csv")
    def session_csv(sid: int):
        v = session_detail(sid)
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow([f"{v.get('kind', '')} {v.get('title', '')}".strip(),
                    datetime.fromtimestamp(v["started"]).strftime("%Y-%m-%d %H:%M"),
                    "ชั้น " + ", ".join(v.get("classes") or []) if v.get("classes") else ""])
        w.writerow(["สถานะ", "ชั้น", "เลขที่", "ชื่อ-นามสกุล", "เวลา", "กลุ่ม/ตำแหน่ง", "ความมั่นใจ", "อารมณ์", "บันทึกเอง"])
        for a in v["attendance"]:
            w.writerow(["มา", a.get("klass") or "", a.get("no") or "", a["name"],
                        datetime.fromtimestamp(a["ts"]).strftime("%H:%M:%S"),
                        "" if a.get("role") == "student" else (a.get("dept") or ""),
                        f"{(a.get('score') or 0) * 100:.0f}%" if a.get("score") else "", a.get("emotion") or "",
                        "✋" if a.get("manual") else ""])
        for a in v["absent"]:
            w.writerow(["ไม่พบ", a["klass"], a.get("no") or "", a["name"], "", "", "", "",
                        "" if a.get("has_face") else "ไม่มีรูปในระบบ"])
        fn = f"checkin_{sid}_{datetime.fromtimestamp(v['started']).strftime('%Y%m%d_%H%M')}.csv"
        return Response(("\ufeff" + buf.getvalue()).encode("utf-8"), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{fn}"'})

    @app.get("/api/smiles")
    def smiles(day: str | None = None):
        day = day or datetime.now().strftime("%Y-%m-%d")
        th = {pid: p.get("thumb") for pid, p in S.gallery.persons.items()}
        rows = S.db.smiles(day)
        for r in rows:
            r["thumb"] = th.get(r["pid"])
        return {**S.db.smile_stats(day), "smiles": rows}

    @app.get("/api/sync")
    def sync_state():
        return S.sync_state

    @app.post("/api/photos/upload")
    async def upload_photo(req: Request, name: str, dept: str = ""):
        """Save a staff photo into the local master folder (dept sub-folder) and analyse it."""
        data = await req.body()
        name = " ".join(name.split())
        if not name or not data:
            raise HTTPException(400, "ต้องระบุชื่อและรูป")
        img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            from .gallery import read_image
            img = read_image(data)
        if img is None:
            return {"ok": False, "message": "ไฟล์นี้ไม่ใช่รูปภาพ"}
        face, _ = await asyncio.to_thread(S.enroll_engine.find_main_face, img)
        if face is None:
            return {"ok": False, "message": "😶 ไม่พบใบหน้าในรูปนี้ ลองใช้รูปหน้าตรงที่ชัดขึ้น"}
        folder = os.path.join(S.cfg.photo_dir, safe_name(dept)) if dept.strip() else S.cfg.photo_dir
        os.makedirs(folder, exist_ok=True)
        ext = ".png" if data[:4] == b"\x89PNG" else ".jpg"
        base = safe_name(name)
        fn, i = base + ext, 2
        existing = {f.lower() for f in os.listdir(folder)}
        while fn.lower() in existing or any(fn.lower().replace(ext, e) in existing for e in IMAGE_EXT):
            fn, i = f"{base} ({i}){ext}", i + 1
        with open(os.path.join(folder, fn), "wb") as fh:
            fh.write(data)
        S.start_sync(download=False)
        return {"ok": True, "file": os.path.relpath(os.path.join(folder, fn), S.cfg.photo_dir)}

    @app.post("/api/photos/open")
    def open_folder():
        p = S.cfg.photo_dir
        ensure_photo_dir(p)
        try:
            if os.name == "nt":
                os.startfile(p)  # noqa: S606  (local desktop app)
            elif sys.platform == "darwin":
                subprocess.Popen(["open", p])
            else:
                subprocess.Popen(["xdg-open", p])
            return {"ok": True, "path": p}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "path": p, "message": str(e)}

    # ------------------------------------------------------------------ persons
    @app.get("/api/persons")
    def persons():
        return S.persons_list()

    @app.post("/api/persons/{pid}/enabled")
    async def person_enabled(pid: str, req: Request):
        b = await req.json()
        S.gallery.set_enabled(pid, bool(b.get("enabled", True)))
        return {"ok": True}

    @app.post("/api/persons/{pid}/reset_camera")
    def person_reset(pid: str):
        S.gallery.remove_person_camera_samples(pid)
        return {"ok": True}

    @app.get("/api/persons/{pid}")
    def person_detail(pid: str):
        p = S.gallery.persons.get(pid)
        if not p:
            raise HTTPException(404)
        photos = [{k: v for k, v in m.items() if k != "emb"} for m in S.gallery.photo_cache.values()
                  if m["pid"] == pid]
        return {"person": p, "photos": photos, "events": S.db.events(pid=pid, limit=200)}

    @app.post("/api/enroll_camera")
    async def enroll_camera(req: Request):
        b = await req.json()
        name = (b.get("name") or "").strip()
        pid = b.get("pid")
        if not pid and not name:
            raise HTTPException(400, "ต้องระบุชื่อ")
        if not pid:
            pid = parse_person(name, [])["pid"]
        p = S.gallery.persons.get(pid, {})
        name = p.get("name") or name
        dept = b.get("dept") or p.get("dept") or "ลงทะเบียนจากกล้อง"
        if S.enroll_state.get("running"):
            return {"ok": False, "message": "กำลังลงทะเบียนอยู่"}
        if S.pipeline.last_frame is None or time.time() - S.pipeline.last_frame_ts > 3:
            return {"ok": False, "message": "ยังไม่มีภาพจากกล้อง กรุณาเปิดกล้องก่อน"}
        S.enroll_state = {"running": True, "pid": pid}

        def job():
            def prog(i, n):
                S.bus.emit({"type": "enroll", "pid": pid, "name": name, "done": i, "total": n})
            embs, thumb = S.pipeline.capture_samples(int(b.get("samples", 6)), progress=prog)
            if embs:
                S.gallery.add_camera_samples(pid, name, dept, embs, thumb)
            S.enroll_state = {"running": False}
            S.bus.emit({"type": "enroll", "pid": pid, "name": name, "finished": True, "added": len(embs)})

        threading.Thread(target=job, daemon=True).start()
        return {"ok": True, "pid": pid}

    @app.get("/api/insights")
    def insights():
        persons = S.gallery.persons
        return {
            "similar": [{**d, "a_name": persons.get(d["a"], {}).get("name"),
                         "b_name": persons.get(d["b"], {}).get("name")} for d in S.gallery.similar_pairs()],
            "no_face": [{"pid": p["pid"], "name": p["name"], "files": p["no_face"]}
                        for p in persons.values() if p.get("no_face")],
            "outliers": [{"pid": p["pid"], "name": p["name"], "files": p["outliers"]}
                         for p in persons.values() if p.get("outliers")],
            "zero_face": [{"pid": p["pid"], "name": p["name"]} for p in persons.values() if not p["faces"]],
            "stats": S.gallery.stats(),
        }

    @app.post("/api/adaptive/reset")
    def adaptive_reset():
        S.gallery.reset_adaptive()
        return {"ok": True}

    # ------------------------------------------------------------------ events
    @app.get("/api/events")
    def events(day: str | None = None, pid: str | None = None, since: str | None = None,
               until: str | None = None, limit: int = 500):
        return S.db.events(day=day, pid=pid, since=since, until=until, limit=limit)

    @app.delete("/api/events/{eid}")
    def del_event(eid: int):
        S.db.delete_event(eid)
        return {"ok": True}

    @app.post("/api/events/manual")
    async def manual_event(req: Request):
        b = await req.json()
        p = S.gallery.persons.get(b.get("pid", ""))
        if not p:
            raise HTTPException(404, "ไม่พบบุคลากร")
        ev = S.db.add_event(p["pid"], p["name"], p["dept"], None, None, camera="manual", manual=True)
        ev.update(type="entry", thumb=p.get("thumb"), code=p.get("code"))
        S.pipeline.person_seen[p["pid"]] = time.time()
        S.bus.emit(ev)
        S.sheet.log_entry(ev)
        return ev

    @app.get("/api/unknowns")
    def unknowns(day: str | None = None):
        return S.db.unknowns(day=day)

    @app.get("/api/dashboard")
    def dashboard(day: str | None = None):
        day = day or datetime.now().strftime("%Y-%m-%d")
        d = S.db.dashboard(day)
        thumbs = {pid: p.get("thumb") for pid, p in S.gallery.persons.items()}
        for r in d["people_today"] + d["month_top"]:
            r["thumb"] = thumbs.get(r["pid"])
        d["staff_total"] = len(S.gallery.persons)
        return d

    @app.get("/api/export.csv")
    def export_csv(since: str | None = None, until: str | None = None, summary: bool = False):
        buf = io.StringIO()
        buf.write("﻿")
        w = csv.writer(buf)
        if summary:
            w.writerow(["ชื่อ-สกุล", "กลุ่มสาระ/ฝ่าย", "จำนวนครั้งที่เข้า", "ครั้งแรก", "ครั้งล่าสุด"])
            for r in S.db.counts_by_person(since=since, until=until):
                w.writerow([r["name"], r["dept"], r["n"],
                            datetime.fromtimestamp(r["first"]).strftime("%Y-%m-%d %H:%M:%S"),
                            datetime.fromtimestamp(r["last"]).strftime("%Y-%m-%d %H:%M:%S")])
        else:
            w.writerow(["ลำดับ", "วันที่", "เวลา", "ชื่อ-สกุล", "กลุ่มสาระ/ฝ่าย", "ครั้งที่ (วันนี้)",
                        "ครั้งที่ (สะสม)", "ความมั่นใจ", "อารมณ์ขณะเข้า", "บันทึกโดย"])
            for r in reversed(S.db.events(since=since, until=until, limit=100000)):
                dt = datetime.fromtimestamp(r["ts"])
                w.writerow([r["id"], dt.strftime("%Y-%m-%d"), dt.strftime("%H:%M:%S"), r["name"], r["dept"],
                            r["count_today"], r["count_total"],
                            f"{r['score'] * 100:.0f}%" if r["score"] else "-",
                            r.get("emotion") or "-",
                            "ผู้ดูแล" if r["manual"] else "กล้อง AI"])
        fn = f"facepwk_{since or 'all'}_{until or 'now'}{'_summary' if summary else ''}.csv"
        return Response(buf.getvalue().encode("utf-8"), media_type="text/csv",
                        headers={"Content-Disposition": f"attachment; filename={fn}"})

    # ------------------------------------------------------------------ sheet / camera
    @app.post("/api/sheet/test")
    def sheet_test():
        try:
            return {"ok": True, "result": S.sheet.test()}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "message": str(e)}

    @app.post("/api/sheet/roster")
    def sheet_roster():
        try:
            S.sheet.push_roster(S.gallery.persons)
            return {"ok": True}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "message": str(e)}

    @app.post("/api/pause")
    async def pause(req: Request):
        b = await req.json()
        S.pipeline.paused = bool(b.get("paused"))
        return {"ok": True, "paused": S.pipeline.paused}

    @app.get("/api/cameras")
    def cameras():
        found = []
        for i in range(5):
            cap = cv2.VideoCapture(i, cv2.CAP_DSHOW) if os.name == "nt" else cv2.VideoCapture(i)
            if cap.isOpened():
                ok, _ = cap.read()
                if ok:
                    found.append(i)
            cap.release()
        return {"cameras": found}

    @app.post("/api/identify")
    async def identify(req: Request):
        """Upload a photo and see who it is (handy for testing)."""
        data = await req.body()
        img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            raise HTTPException(400, "ไฟล์รูปไม่ถูกต้อง")
        faces = S.enroll_engine.detect(img, 640, 0.5)
        S.enroll_engine.embed(img, faces)
        out = []
        for f in faces:
            m = S.gallery.match(f.embedding, topk=3, emb2=f.embedding2)
            out.append({"bbox": [float(v) for v in f.bbox],
                        "matches": [{"pid": pid, "name": S.gallery.persons.get(pid, {}).get("name"),
                                     "thumb": S.gallery.persons.get(pid, {}).get("thumb"),
                                     "score": round(min(s, 1.0), 3)} for pid, s in m]})
        return {"w": img.shape[1], "h": img.shape[0], "faces": out,
                "threshold": S.cfg["match_threshold"]}

    # ------------------------------------------------------------------ websocket
    @app.websocket("/ws")
    async def ws(sock: WebSocket):
        await sock.accept()
        q = S.bus.subscribe()
        alive = True

        async def sender():
            last_seq = 0
            while alive:
                sent = False
                try:
                    while True:
                        ev = q.get_nowait()
                        await sock.send_text(json.dumps({"type": "event", "event": ev}, ensure_ascii=False, default=_jdefault))
                        sent = True
                except queue.Empty:
                    pass
                if S.cfg["camera_mode"] == "server" and S.camera.latest and S.camera.latest[0] != last_seq:
                    seq, jpg, res = S.camera.latest
                    last_seq = seq
                    await sock.send_text(json.dumps({"type": "frame", "img": base64.b64encode(jpg).decode(),
                                                     "res": res}, ensure_ascii=False, default=_jdefault))
                    sent = True
                elif S.cfg["camera_mode"] == "server" and S.camera.error:
                    await sock.send_text(json.dumps({"type": "camera_error", "message": S.camera.error},
                                                    ensure_ascii=False, default=_jdefault))
                    await asyncio.sleep(1)
                await asyncio.sleep(0.01 if sent else 0.02)

        task = asyncio.create_task(sender())
        try:
            while True:
                msg = await sock.receive()
                if msg.get("type") == "websocket.disconnect":
                    break
                if msg.get("bytes") and S.cfg["camera_mode"] == "browser":
                    img = cv2.imdecode(np.frombuffer(msg["bytes"], np.uint8), cv2.IMREAD_COLOR)
                    if img is not None:
                        res = await asyncio.to_thread(S.pipeline.process, img)
                        await sock.send_text(json.dumps({"type": "result", "res": res}, ensure_ascii=False, default=_jdefault))
        except WebSocketDisconnect:
            pass
        finally:
            alive = False
            task.cancel()
            S.bus.unsubscribe(q)

    return app
