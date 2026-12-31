"""Real-time pipeline: camera -> detect -> track -> recognise (multi-frame voting) -> count entries."""
from __future__ import annotations

import os
import queue
import sys
import threading
import time
from collections import Counter, deque

import cv2
import numpy as np

from .engine import (SCRFD, ArcFace, EmotionNet, Face, align_face, describe_emotion, emotion_crop, face_quality,
                     imwrite, kps_plausible, refine_face)
from .gallery import face_thumb


def iou(a, b) -> float:
    x1, y1 = max(a[0], b[0]), max(a[1], b[1])
    x2, y2 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    ua = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / ua if ua > 0 else 0.0


class Track:
    _next = 1

    def __init__(self, face, now):
        self.id = Track._next
        Track._next += 1
        self.bbox = face.bbox.astype(np.float32).copy()
        self.kps = face.kps
        self.det = face.score
        self.first_seen = self.last_seen = now
        self.frames = 1
        self.status = "detecting"     # detecting -> verifying -> confirmed | unknown
        self.votes: deque = deque(maxlen=7)
        self.scores: dict[str, list] = {}
        self.pid = None
        self.score = 0.0
        self.candidate = None
        self.pending = False
        self.last_rec = 0.0
        self.quality = {}
        self.counted = False
        self.unknown_logged = False
        self.event = None
        self.recs = 0
        self.emo_probs = None         # EMA-smoothed emotion probabilities
        self.emo_va = (0.0, 0.0)
        self.emotion = None           # dict from describe_emotion
        self.last_emo = 0.0
        self.last_emb = None          # latest face embedding (used to de-duplicate strangers)
        self.attended = None          # activity session id this face was checked into
        self.smile = "waiting"        # smile mode: waiting -> smiled

    def update(self, face, now):
        a = 0.55
        self.bbox = a * face.bbox + (1 - a) * self.bbox
        self.kps = face.kps
        self.det = face.score
        self.last_seen = now
        self.frames += 1


class EventBus:
    def __init__(self):
        self.subs: list[queue.Queue] = []
        self.lock = threading.Lock()

    def subscribe(self) -> queue.Queue:
        q = queue.Queue(maxsize=200)
        with self.lock:
            self.subs.append(q)
        return q

    def unsubscribe(self, q):
        with self.lock:
            if q in self.subs:
                self.subs.remove(q)

    def emit(self, ev: dict):
        with self.lock:
            for q in self.subs:
                try:
                    q.put_nowait(ev)
                except queue.Full:
                    pass


class Pipeline:
    def __init__(self, cfg, gallery, db, models: dict, data_dir: str, bus: EventBus, on_entry=None):
        self.cfg, self.gallery, self.db, self.bus = cfg, gallery, db, bus
        self.on_entry = on_entry
        self.data_dir = data_dir
        self.snap_dir = os.path.join(data_dir, "snapshots")
        os.makedirs(self.snap_dir, exist_ok=True)
        self.detector = SCRFD(models["live_det"], threads=2)  # leave cores for recognition
        # accurate detector, run only on the face region right before recognition
        self.refiner = SCRFD(models["enroll_det"], threads=2) if os.path.exists(models.get("enroll_det", "")) else None
        self.recent_unknowns: deque = deque(maxlen=50)   # (ts, embedding) of strangers already logged
        self.rejected = 0                 # faces skipped because their landmarks looked wrong
        self.recognizer = ArcFace(models["rec"])
        self.emotion_net = None
        self.load_emotion(models.get("emotion"))
        self.emo_ms = 0.0
        self.tracks: dict[int, Track] = {}
        self.lock = threading.RLock()
        self.rec_q: queue.Queue = queue.Queue(maxsize=8)
        self.person_seen: dict[str, float] = {}
        self.last_frame = None
        self.last_frame_ts = 0.0
        self.fps = 0.0
        self.det_ms = 0.0
        self.rec_ms = 0.0
        self._fps_t = time.time()
        self._fps_n = 0
        self.paused = False
        self.running = True
        self.session = db.open_session()          # activity check-in session (None = not started)
        threading.Thread(target=self._rec_worker, daemon=True, name="rec-worker").start()
        # init "last seen" from history so a restart doesn't double count
        for r in db.q("SELECT pid, MAX(ts) t FROM events GROUP BY pid"):
            self.person_seen[r["pid"]] = r["t"]

    def load_emotion(self, path):
        if path and os.path.exists(path):
            try:
                self.emotion_net = EmotionNet(path)
            except Exception as e:  # noqa: BLE001
                print("[emotion] cannot load model:", e)

    def set_recognizer(self, path):
        with self.lock:
            self.recognizer = ArcFace(path)
            self.tracks.clear()

    # ------------------------------------------------------------------ main step
    def process(self, frame: np.ndarray) -> dict:
        now = time.time()
        self.last_frame, self.last_frame_ts = frame, now
        h, w = frame.shape[:2]
        if self.paused:
            return {"w": w, "h": h, "faces": [], "fps": 0, "paused": True}
        t0 = time.time()
        faces = self.detector.detect(frame, self._det_size(), float(self.cfg["det_thresh"]))
        self.det_ms = 0.8 * self.det_ms + 0.2 * (time.time() - t0) * 1000
        with self.lock:
            for tid in [tid for tid, t in self.tracks.items() if now - t.last_seen > 1.2]:
                del self.tracks[tid]
            # --- associate detections with tracks (greedy IoU, then centre distance)
            pairs = []
            for tid, t in self.tracks.items():
                tw = max(t.bbox[2] - t.bbox[0], 1.0)
                tc = ((t.bbox[0] + t.bbox[2]) / 2, (t.bbox[1] + t.bbox[3]) / 2)
                for i, f in enumerate(faces):
                    v = iou(t.bbox, f.bbox)
                    if v <= 0.2:
                        # fallback: centre distance relative to face size (fast movement / low fps)
                        fc = ((f.bbox[0] + f.bbox[2]) / 2, (f.bbox[1] + f.bbox[3]) / 2)
                        dist = ((tc[0] - fc[0]) ** 2 + (tc[1] - fc[1]) ** 2) ** 0.5 / tw
                        fw = f.bbox[2] - f.bbox[0]
                        if dist < 0.6 and 0.6 < fw / tw < 1.6:
                            v = 0.2 * (1 - dist / 0.6)
                        else:
                            continue
                    pairs.append((v, tid, i))
            pairs.sort(reverse=True)
            used_t, used_f = set(), set()
            for v, tid, i in pairs:
                if tid in used_t or i in used_f:
                    continue
                self.tracks[tid].update(faces[i], now)
                used_t.add(tid)
                used_f.add(i)
            for i, f in enumerate(faces):
                if i not in used_f:
                    t = Track(f, now)
                    self.tracks[t.id] = t

            out = []
            for t in self.tracks.values():
                visible = now - t.last_seen < 0.05
                if visible:
                    self._maybe_recognise(t, frame, now)
                    mode = self.mode
                    if t.status == "confirmed" and t.pid:
                        if mode == "activity":
                            self._handle_attendance(t, frame, w, h)
                        elif mode == "smile":
                            self._handle_smile(t, frame)
                        else:
                            self._handle_presence(t, frame, now, w, h)
                    elif t.status == "unknown" and not t.unknown_logged and mode == "room":
                        self._handle_unknown(t, frame)     # stranger alerts only make sense at a door
                out.append(self._track_json(t, now))
        self._tick_fps()
        return {"w": w, "h": h, "faces": out, "fps": round(self.fps, 1), "mode": self.mode,
                "det_ms": round(self.det_ms, 1), "rec_ms": round(self.rec_ms, 1)}

    def _tick_fps(self):
        self._fps_n += 1
        dt = time.time() - self._fps_t
        if dt >= 1.0:
            self.fps = self._fps_n / dt
            self._fps_n, self._fps_t = 0, time.time()

    def _track_json(self, t: Track, now) -> dict:
        need = int(self.cfg["confirm_votes"])
        top = Counter(v for v in t.votes if v and v not in ("?", "unknown")).most_common(1)
        progress = min(1.0, (top[0][1] / need) if top else 0.0)
        if t.status == "confirmed":
            progress = 1.0
        p = self.gallery.persons.get(t.pid or t.candidate or "", {})
        return {"id": t.id, "bbox": [round(float(v), 1) for v in t.bbox],
                "kps": [[round(float(x), 1), round(float(y), 1)] for x, y in t.kps],
                "status": t.status, "pid": t.pid, "candidate": t.candidate,
                "name": p.get("name"), "dept": p.get("dept"), "thumb": p.get("thumb"),
                "role": p.get("role"), "klass": p.get("klass"), "no": p.get("no"),
                "subtitle": p.get("subtitle"), "smile": t.smile,
                "score": round(t.score, 3), "progress": round(progress, 2),
                "quality": t.quality, "age": round(now - t.first_seen, 1),
                "event": t.event, "lost": now - t.last_seen > 0.05,
                "emotion": t.emotion if self._emotion_on() else None}

    def _emotion_on(self) -> bool:
        return self.emotion_net is not None and (bool(self.cfg.get("emotion", True)) or self.mode == "smile")

    # ------------------------------------------------------------------ modes
    MODES = ("activity", "room", "smile")

    @property
    def mode(self) -> str:
        m = self.cfg.get("scan_mode", "room")
        return m if m in self.MODES else "room"

    def _det_size(self) -> int:
        # a crowd at the flag pole is far from the camera: look at the frame in more detail
        if self.mode == "activity":
            return max(int(self.cfg["det_size"]), int(self.cfg.get("activity_det_size", 640)))
        return int(self.cfg["det_size"])

    def _min_face(self) -> float:
        if self.mode == "activity":
            return min(float(self.cfg["min_face"]), float(self.cfg.get("activity_min_face", 40)))
        return float(self.cfg["min_face"])

    def set_session(self, session):
        with self.lock:
            self.session = session
            for t in self.tracks.values():
                t.attended = None

    # ------------------------------------------------------------------ recognition
    def _maybe_recognise(self, t: Track, frame, now):
        if t.pending:
            return
        interval = 2.0 if t.status == "confirmed" else (1.5 if t.status == "unknown" else 0.1)
        rec_due = now - t.last_rec >= interval
        emo_due = self._emotion_on() and now - t.last_emo >= 0.35
        if not (rec_due or emo_due):
            return
        f = Face(bbox=t.bbox.copy(), score=t.det, kps=t.kps)
        q = face_quality(frame, f)
        q["ok"] = (q["size"] >= self._min_face() and q["sharp"] >= float(self.cfg["min_sharpness"])
                   and q["frontal"] > 0.25 and 35 < q["bright"] < 235)
        t.quality = {k: (round(v, 2) if isinstance(v, float) else v) for k, v in q.items()}
        if not q["ok"]:
            # mood still works on slightly soft / small faces
            if not (emo_due and q["size"] >= 40 and q["frontal"] > 0.15):
                return
            rec_due = False
        # alignment happens in the worker (after landmark refinement) so the camera loop stays fast
        crop = (frame, t.bbox.copy(), t.kps.copy()) if rec_due else None
        ecrop = emotion_crop(frame, t.bbox) if emo_due else None
        try:
            self.rec_q.put_nowait((t, crop, q, ecrop))
            t.pending = True
            if rec_due:
                t.last_rec = now
            if emo_due:
                t.last_emo = now
        except queue.Full:
            pass

    def _rec_worker(self):
        """Embeds queued faces in batches (one ONNX call for everyone in view)."""
        while self.running:
            batch = [self.rec_q.get()]
            while len(batch) < 8:
                try:
                    batch.append(self.rec_q.get_nowait())
                except queue.Empty:
                    break
            try:
                rec = []
                for b in batch:
                    if b[1] is None:
                        continue
                    aligned = self._prepare(b[0], *b[1], b[2])
                    if aligned is not None:
                        rec.append((b[0], aligned, b[2], b[3]))
                if rec:
                    t0 = time.time()
                    embs = self.recognizer.embed_aligned([b[1] for b in rec], flip=False)
                    self.rec_ms = 0.8 * self.rec_ms + 0.2 * (time.time() - t0) * 1000 / len(rec)
                    for (t, _, q, _), emb in zip(rec, embs):
                        matches = self.gallery.match(emb)
                        with self.lock:
                            self._vote(t, emb, matches, q)
                emo = [b for b in batch if b[3] is not None]
                if emo and self.emotion_net is not None:
                    t0 = time.time()
                    preds = self.emotion_net.predict([b[3] for b in emo])
                    self.emo_ms = 0.8 * self.emo_ms + 0.2 * (time.time() - t0) * 1000 / len(emo)
                    for b, pr in zip(emo, preds):
                        self._update_emotion(b[0], pr)
            except Exception as e:  # noqa: BLE001
                print("[rec] error:", e)
            finally:
                for b in batch:
                    b[0].pending = False

    def _prepare(self, t: Track, frame, bbox, kps, q) -> np.ndarray | None:
        """Refine landmarks with the accurate detector, sanity-check them and align the face.
        Returns None when the face should not be used for recognition this time."""
        if self.refiner is not None:
            try:
                rf = refine_face(self.refiner, frame, bbox)
            except Exception:  # noqa: BLE001
                rf = None
            if rf is None:
                # the accurate detector sees no face here: blurred, half out of view or not a face
                self.rejected += 1
                return None
            kps = rf.kps
            rq = face_quality(frame, rf)
            q["frontal"] = rq["frontal"]
            if rq["frontal"] <= 0.25:
                self.rejected += 1
                return None
        if not kps_plausible(kps, bbox):
            self.rejected += 1
            return None
        return align_face(frame, kps)

    @staticmethod
    def _update_emotion(t: Track, pr: dict):
        """Smooth over ~1 s so the mood label doesn't flicker on every frame."""
        a = 0.45
        if t.emo_probs is None:
            t.emo_probs, t.emo_va = pr["probs"], (pr["valence"], pr["arousal"])
        else:
            t.emo_probs = a * pr["probs"] + (1 - a) * t.emo_probs
            t.emo_va = (a * pr["valence"] + (1 - a) * t.emo_va[0], a * pr["arousal"] + (1 - a) * t.emo_va[1])
        t.emotion = describe_emotion(t.emo_probs, *t.emo_va)

    def _vote(self, t: Track, emb, matches, q):
        cfg = self.cfg
        th, unk, margin = float(cfg["match_threshold"]), float(cfg["unknown_threshold"]), float(cfg["margin"])
        need = int(cfg["confirm_votes"])
        if not matches:
            # gallery is empty (first start, or still analysing photos): we cannot tell who this
            # is yet, so don't call staff "strangers" and fill the stranger log with them
            return
        t.recs += 1
        t.last_emb = emb
        s1 = matches[0][1] if matches else 0.0
        s2 = matches[1][1] if len(matches) > 1 else 0.0
        pid = matches[0][0] if matches else None
        if pid and s1 >= th and (s1 - s2) >= margin:
            t.votes.append(pid)
            t.scores.setdefault(pid, []).append(s1)
            t.candidate = pid
        elif s1 < unk:
            t.votes.append("unknown")
        else:
            t.votes.append("?")
            t.candidate = pid
        counts = Counter(v for v in t.votes if v not in ("?", "unknown"))
        top = counts.most_common(1)
        strong = bool(top) and top[0][1] >= 2 and np.mean(t.scores.get(top[0][0], [0])[-2:]) >= 0.6
        if top and (top[0][1] >= need or strong):
            best = top[0][0]
            if t.status != "confirmed" or t.pid != best:
                t.status, t.pid = "confirmed", best
                t.counted = False
            sc = t.scores.get(best, [s1])
            t.score = float(np.mean(sc[-need:]))
            # learn only from unambiguous, well-established identities so a look-alike can never
            # slowly "teach" the gallery the wrong face
            if (cfg.get("adaptive_learning") and pid == best and s1 > 0.55 and (s1 - s2) >= 0.15
                    and top[0][1] >= need and q.get("frontal", 0) > 0.6 and q.get("size", 0) > 90):
                self.gallery.learn(best, emb)
        elif t.status != "confirmed":
            n_unknown = sum(1 for v in t.votes if v == "unknown")
            if n_unknown >= max(3, need + 1) and not counts:
                t.status = "unknown"
                t.score = s1
            elif counts or t.votes:
                t.status = "verifying"
                t.score = s1

    # ------------------------------------------------------------------ entries
    def _in_zone(self, t, w, h) -> bool:
        z = self.cfg.get("entry_zone") or [0, 0, 1, 1]
        cx = (t.bbox[0] + t.bbox[2]) / 2 / w
        cy = (t.bbox[1] + t.bbox[3]) / 2 / h
        return z[0] <= cx <= z[2] and z[1] <= cy <= z[3]

    def _handle_presence(self, t: Track, frame, now, w, h):
        pid = t.pid
        last = self.person_seen.get(pid, 0)
        if not t.counted and self._in_zone(t, w, h):
            gap = float(self.cfg["entry_gap_seconds"])
            if now - last >= gap:
                self._register_entry(t, frame, now)
            else:
                t.event = {"type": "present", "since_last": round(now - last)}
            t.counted = True
        if t.counted:
            self.person_seen[pid] = now

    def _handle_attendance(self, t: Track, frame, w, h):
        """Activity mode: check each recognised person in once per session (flag pole, class ...)."""
        ses = self.session
        if not ses or t.attended == ses["id"] or not self._in_zone(t, w, h):
            return
        t.attended = ses["id"]
        p = self.gallery.persons.get(t.pid, {})
        emo = t.emotion if self._emotion_on() else None
        rec = self.db.mark_present(ses["id"], t.pid, p.get("name", t.pid), p.get("role", ""), p.get("klass", ""),
                                   p.get("no", ""), p.get("dept", ""), round(t.score, 3), "",
                                   f"{emo['emoji']} {emo['label']}" if emo else "", emo["happy"] if emo else None)
        if rec is None:
            t.event = {"type": "attend", "again": True}
            return
        rec["snapshot"] = self._save_snapshot(frame, t.bbox, "att")
        self.db.x("UPDATE attendance SET snapshot=? WHERE id=?", (rec["snapshot"], rec["id"]))
        t.event = {"type": "attend", "present": rec["present"]}
        rec.update(type="attend", thumb=p.get("thumb"), subtitle=p.get("subtitle"), title=ses.get("title"))
        self.bus.emit(rec)

    def _is_smiling(self, t: Track) -> bool:
        if t.emo_probs is None or not t.emotion:
            return False
        hap = float(t.emo_probs[4])           # EMO_CLASSES index of "happiness"
        return hap >= float(self.cfg.get("smile_threshold", 0.5)) or (
            t.emotion["key"] in ("very_happy", "smile") and t.emotion["happy"] >= 60)

    def _handle_smile(self, t: Track, frame):
        """Smile mode: "วันนี้คุณยิ้มหรือยัง" - the name is revealed (and spoken) only after a smile."""
        if t.smile == "smiled" or not self._is_smiling(t):
            return
        t.smile = "smiled"
        p = self.gallery.persons.get(t.pid, {})
        snap = self._save_snapshot(frame, t.bbox, "smile")
        happy = t.emotion["happy"] if t.emotion else None
        rec = self.db.add_smile(t.pid, p.get("name", t.pid), p.get("role", ""), p.get("klass", ""),
                                p.get("dept", ""), happy, snap)
        ev = {"type": "smile", "pid": t.pid, "name": p.get("name", t.pid), "role": p.get("role"),
              "klass": p.get("klass"), "dept": p.get("dept"), "subtitle": p.get("subtitle"),
              "thumb": p.get("thumb"), "snapshot": snap, "happy": happy, "emo": t.emotion,
              "ts": time.time(), "first_today": rec is not None,
              "smiles_today": rec["smiles_today"] if rec else None}
        t.event = {"type": "smile"}
        self.bus.emit(ev)

    def _save_snapshot(self, frame, bbox, prefix) -> str:
        day = time.strftime("%Y-%m-%d")
        d = os.path.join(self.snap_dir, day)
        os.makedirs(d, exist_ok=True)
        fn = f"{prefix}_{int(time.time() * 1000)}.jpg"
        imwrite(os.path.join(d, fn), face_thumb(frame, bbox, 260), 86)
        return f"{day}/{fn}"

    def _register_entry(self, t: Track, frame, now):
        p = self.gallery.persons.get(t.pid, {})
        snap = self._save_snapshot(frame, t.bbox, "in")
        emo = t.emotion if self._emotion_on() else None
        mood = f"{emo['emoji']} {emo['label']}" if emo else ""
        ev = self.db.add_event(t.pid, p.get("name", t.pid), p.get("dept", ""), round(t.score, 3), snap,
                               camera=self.cfg.get("room_name", ""), ts=now, emotion=mood,
                               happy=emo["happy"] if emo else None)
        ev.update(type="entry", thumb=p.get("thumb"), code=p.get("code"), emo=emo, role=p.get("role"),
                  klass=p.get("klass"), subtitle=p.get("subtitle"))
        t.event = {"type": "entry", "id": ev["id"], "count_today": ev["count_today"]}
        self.bus.emit(ev)
        if self.on_entry:
            self.on_entry(ev)

    def _handle_unknown(self, t: Track, frame):
        t.unknown_logged = True
        now = time.time()
        if t.last_emb is not None:
            # the same stranger walking out of view and back in is one visitor, not many
            for ts, e in self.recent_unknowns:
                if now - ts < 600 and float(e @ t.last_emb) > 0.45:
                    return
            self.recent_unknowns.append((now, t.last_emb))
        snap = None
        if self.cfg.get("save_unknowns"):
            snap = self._save_snapshot(frame, t.bbox, "unk")
            self.db.add_unknown(snap, t.candidate, round(t.score, 3))
        self.bus.emit({"type": "unknown", "ts": time.time(), "snapshot": snap, "score": round(t.score, 3)})

    # ------------------------------------------------------------------ enrollment from camera
    def capture_samples(self, n=5, timeout=15.0, progress=None) -> tuple[list, np.ndarray | None]:
        embs, thumb, last_ts = [], None, 0
        t_end = time.time() + timeout
        while len(embs) < n and time.time() < t_end:
            if self.last_frame is None or self.last_frame_ts == last_ts:
                time.sleep(0.05)
                continue
            frame, last_ts = self.last_frame.copy(), self.last_frame_ts
            faces = self.detector.detect(frame, 640, 0.6)
            if not faces:
                continue
            f = max(faces, key=lambda x: x.width * x.height)
            q = face_quality(frame, f)
            if q["size"] < 70 or q["sharp"] < 20:
                continue
            e = self.recognizer.embed_aligned([align_face(frame, f.kps)])[0]
            # prefer variety (pose/expression); after half the time accept anything decent
            limit = 0.95 if time.time() < t_end - timeout / 2 else 1.01
            if embs and max(float(e @ x) for x in embs) > limit:
                continue
            embs.append(e)
            if thumb is None or q["frontal"] > 0.8:
                thumb = face_thumb(frame, f.bbox)
            if progress:
                progress(len(embs), n)
            time.sleep(0.25)
        return embs, thumb


class CameraLoop:
    """Server-side camera capture (USB webcam index or RTSP/HTTP stream)."""

    def __init__(self, pipeline: Pipeline, cfg):
        self.p, self.cfg = pipeline, cfg
        self.cap = None
        self.running = False
        self.latest = None        # (seq, jpeg bytes, result)
        self.seq = 0
        self.error = None
        self._frame = None
        self._frame_seq = 0
        self.lock = threading.Lock()

    def start(self):
        if self.running:
            return
        self.running = True
        self.error = None
        threading.Thread(target=self._reader, daemon=True, name="cam-reader").start()
        threading.Thread(target=self._worker, daemon=True, name="cam-worker").start()

    def stop(self):
        self.running = False
        time.sleep(0.3)
        if self.cap is not None:
            self.cap.release()
            self.cap = None

    def _open(self):
        src = str(self.cfg.get("camera_source", "0")).strip()
        if src.isdigit():
            idx = int(src)
            cap = cv2.VideoCapture(idx, cv2.CAP_DSHOW) if os.name == "nt" else cv2.VideoCapture(idx)
            if not cap.isOpened() and os.name == "nt":
                cap = cv2.VideoCapture(idx)
        else:
            cap = cv2.VideoCapture(src)
        if cap.isOpened():
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, int(self.cfg.get("camera_width", 1280)))
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, int(self.cfg.get("camera_height", 720)))
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        return cap

    def _reader(self):
        fails = 0
        while self.running:
            if self.cap is None or not self.cap.isOpened():
                self.cap = self._open()
                if not self.cap.isOpened():
                    self.error = f"เปิดกล้อง '{self.cfg.get('camera_source')}' ไม่ได้ - ลองเปลี่ยนเลขกล้องหรือใช้โหมดกล้องผ่านเบราว์เซอร์"
                    if sys.platform == "darwin":
                        self.error += (" · Mac: เปิด System Settings → Privacy & Security → Camera"
                                       " แล้วอนุญาตให้ Terminal ใช้กล้อง จากนั้นปิดแล้วเปิดโปรแกรมใหม่")
                    time.sleep(2)
                    continue
                self.error = None
            ok, frame = self.cap.read()
            src = str(self.cfg.get("camera_source", ""))
            is_file = os.path.isfile(src)
            if is_file:   # demo / test video: play in real time and loop
                if not ok:
                    self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    continue
                time.sleep(1.0 / max(self.cap.get(cv2.CAP_PROP_FPS) or 15, 1))
            if not ok:
                fails += 1
                if fails > 30:
                    self.cap.release()
                    self.cap = None
                    fails = 0
                time.sleep(0.02)
                continue
            fails = 0
            if self.cfg.get("mirror"):
                frame = cv2.flip(frame, 1)
            with self.lock:
                self._frame = frame
                self._frame_seq += 1

    def _worker(self):
        last = 0
        while self.running:
            with self.lock:
                frame, seq = self._frame, self._frame_seq
            if frame is None or seq == last:
                time.sleep(0.005)
                continue
            last = seq
            try:
                res = self.p.process(frame)
                h, w = frame.shape[:2]
                if w > 1280:
                    frame = cv2.resize(frame, (1280, int(h * 1280 / w)))
                    s = 1280 / w
                    for f in res["faces"]:
                        f["bbox"] = [v * s for v in f["bbox"]]
                        f["kps"] = [[x * s, y * s] for x, y in f["kps"]]
                    res["w"], res["h"] = frame.shape[1], frame.shape[0]
                ok, jpg = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 78])
                self.seq += 1
                self.latest = (self.seq, jpg.tobytes(), res)
            except Exception as e:  # noqa: BLE001
                self.error = f"processing error: {e}"
                time.sleep(0.1)
