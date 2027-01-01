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
from .gallery import face_thumb, second_score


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
        self.raw = self.bbox.copy()              # last detected box (unsmoothed)
        self.vel = np.zeros(2, np.float32)       # px / second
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
        # quality-weighted sum of this face's embeddings over several frames, one per model
        self.fused: list = [None, None]
        self.verified = False         # the accurate detector agreed that this is a face
        self.misses = 0               # times in a row it did not
        self.near: set = set()        # ids of the faces right next to this one
        self.suspect = False          # another face was near: the box may now be on someone else
        self.last_emb = None          # latest face embedding (used to de-duplicate strangers)
        self.attended = None          # activity session id this face was checked into
        self.smile = "waiting"        # smile mode: waiting -> smiled

    def width_px(self) -> float:
        return float(max(self.raw[2] - self.raw[0], 1.0))

    def reset_identity(self):
        self.votes.clear()
        self.scores = {}
        self.fused = [None, None]
        self.pid = self.candidate = None
        self.status = "verifying"
        self.score = 0.0
        self.counted = self.unknown_logged = False
        self.attended = None
        self.smile = "waiting"
        self.event = None
        self.emo_probs, self.emotion = None, None

    def predict(self, now) -> np.ndarray:
        """Where the face should be now (constant velocity): people walking past a camera move
        20-40 px per frame, faster than a smoothed box can follow."""
        dt = min(now - self.last_seen, 0.5)
        return self.raw + np.array([self.vel[0], self.vel[1], self.vel[0], self.vel[1]], np.float32) * dt

    def fuse(self, slot: int, emb, weight: float):
        """Add one frame's embedding. Noise differs from frame to frame while the identity stays,
        so the average of a few small / soft views is much more reliable than any one of them."""
        old = self.fused[slot]
        if old is not None:
            cos = float(emb @ old) / (float(np.linalg.norm(old)) + 1e-9)
            if (second_score(cos) if slot else cos) < 0.15:
                self.votes.clear()           # nothing in common: this is another face, start again
                self.scores = {}
                self.fused = [None, None]
                old = None
        self.fused[slot] = emb * weight if old is None else 0.85 * old + emb * weight

    def fused_unit(self, slot: int):
        v = self.fused[slot]
        return None if v is None else v / (np.linalg.norm(v) + 1e-9)

    def update(self, face, now):
        dt = now - self.last_seen
        if dt > 1e-3:
            c_new = (face.bbox[:2] + face.bbox[2:]) / 2
            c_old = (self.raw[:2] + self.raw[2:]) / 2
            v = (c_new - c_old) / dt
            self.vel = 0.5 * v + 0.5 * self.vel if self.frames > 1 else v
        self.raw = face.bbox.astype(np.float32).copy()
        a = 0.55 if float(np.hypot(*self.vel)) < 3 * self.width_px() else 0.85   # fast: follow tightly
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
        self.second = None                # second recognition model, see _rec_worker
        self.second_first = False         # on this computer the second model is the faster one
        self.second_runs = 0              # faces both models looked at
        self.emotion_net = None
        self.load_emotion(models.get("emotion"))
        self.emo_ms = 0.0
        self.tracks: dict[int, Track] = {}
        self.lock = threading.RLock()
        self.load_second(models.get("rec2"))
        # recognition requests: one (latest) request per face, served by priority, so with a crowd
        # in view every face gets its turn instead of the first few faces hogging the recogniser
        self._req: dict[int, tuple] = {}
        self._req_cv = threading.Condition()
        self.backlog = 0                  # faces waiting for recognition (load indicator)
        self.served = 0                   # faces recognised since start
        self.person_seen: dict[str, float] = {}
        self.last_frame = None
        self.last_frame_ts = 0.0
        self.fps = 0.0
        self.det_ms = 0.0
        self._detail, self._detail_cap, self._detail_t = 1, 9, time.time()   # crowd detection detail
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

    def load_second(self, path):
        """Load the second recognition model and time both, so the quicker one looks first."""
        second, first = None, False
        if path and os.path.exists(path) and self.cfg.get("second_model", True):
            try:
                second = ArcFace(path)
                x = [np.zeros((112, 112, 3), np.uint8)] * 2

                def cost(m):
                    m.embed_aligned(x, flip=False)           # warm up
                    ts = []
                    for _ in range(3):
                        t = time.perf_counter()
                        m.embed_aligned(x, flip=False)
                        ts.append(time.perf_counter() - t)
                    return min(ts)
                # it is also the better one on small faces, so it leads unless clearly slower
                first = cost(second) < 1.3 * cost(self.recognizer)
            except Exception as e:  # noqa: BLE001
                print("[second] cannot load model:", e)
                second = None
        with self.lock:
            self.second, self.second_first = second, first
            for t in self.tracks.values():
                t.fused = [None, None]
                t.last_emb = None

    def set_recognizer(self, path, second=None):
        rec = ArcFace(path)
        with self.lock:
            self.recognizer, self.second = rec, None
            self.recent_unknowns.clear()
            self.tracks.clear()
        self.load_second(second)

    # ------------------------------------------------------------------ main step
    def process(self, frame: np.ndarray) -> dict:
        now = time.time()
        self.last_frame, self.last_frame_ts = frame, now
        h, w = frame.shape[:2]
        if self.paused:
            return {"w": w, "h": h, "faces": [], "fps": 0, "paused": True}
        t0 = time.time()
        sure = float(self.cfg["det_thresh"])
        # a crowd: also follow faces the quick detector is unsure about. They stay hidden until the
        # accurate detector has confirmed them (see _prepare), so posters and bags do not show up.
        faces = self.detector.detect(frame, self._det_size(),
                                     min(sure, 0.4) if self.mode == "activity" and self.refiner is not None else sure)
        self.det_ms = 0.8 * self.det_ms + 0.2 * (time.time() - t0) * 1000
        with self.lock:
            gone = [tid for tid, t in self.tracks.items() if now - t.last_seen > 1.2]
            for tid in gone:
                del self.tracks[tid]
            if gone:
                with self._req_cv:
                    for tid in gone:
                        self._req.pop(tid, None)
            # --- associate detections with tracks (greedy IoU, then centre distance)
            pairs = []
            for tid, t in self.tracks.items():
                pb = t.predict(now)                      # motion-predicted box
                tw = t.width_px()
                tc = ((pb[0] + pb[2]) / 2, (pb[1] + pb[3]) / 2)
                for i, f in enumerate(faces):
                    v = iou(pb, f.bbox)
                    if v <= 0.2:
                        # fallback: centre distance relative to face size (fast movement / low fps)
                        fc = ((f.bbox[0] + f.bbox[2]) / 2, (f.bbox[1] + f.bbox[3]) / 2)
                        dist = ((tc[0] - fc[0]) ** 2 + (tc[1] - fc[1]) ** 2) ** 0.5 / tw
                        fw = f.bbox[2] - f.bbox[0]
                        if dist < 0.6 and 0.7 < fw / tw < 1.4:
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
            for t in self.tracks.values():
                if not t.verified and t.last_seen == now and t.det >= sure:
                    t.verified = True

            self._flag_crossings(now)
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
                if t.verified:
                    out.append(self._track_json(t, now))
        self._tick_fps()
        return {"w": w, "h": h, "faces": out, "fps": round(self.fps, 1), "mode": self.mode,
                "det_ms": round(self.det_ms, 1), "rec_ms": round(self.rec_ms, 1),
                "backlog": self.backlog, "guide": self._guide(now)}

    def _guide(self, now) -> dict | None:
        """Advice for whoever turns the camera over an assembly (activity mode only):
        too_far = zoom in / go closer, wait = hold still until these faces are named,
        slow = turning too fast, ok = everyone in view is done, turn on."""
        if self.mode != "activity":
            return None
        vis = [t for t in self.tracks.values() if t.verified and now - t.last_seen < 0.3]
        small = sum(1 for t in vis if t.width_px() < self._min_face())
        todo = sum(1 for t in vis if t.status in ("detecting", "verifying") and t.recs < 8
                   and t.width_px() >= self._min_face())
        named = sum(1 for t in vis if t.status == "confirmed")
        moving = [t for t in vis if t.frames > 3]
        speed = float(np.median([np.hypot(*t.vel) / t.width_px() for t in moving])) if len(moving) >= 3 else 0.0
        if vis and small > len(vis) / 2:
            state = "too_far"
        elif speed > 6 and todo:
            state = "slow"
        elif todo > max(1, len(vis) * 0.1):
            state = "wait"
        else:
            state = "ok"
        return {"state": state, "faces": len(vis), "named": named, "todo": todo, "small": small,
                "speed": round(speed, 1)}

    def _flag_crossings(self, now):
        """Named faces that come close to another face are re-checked straight away, because that is
        when a box can move from one person to the other and carry the wrong name along."""
        ts = [t for t in self.tracks.values() if now - t.last_seen < 0.5]
        if len(ts) < 2:
            for t in ts:
                t.near = set()
            return
        B = np.stack([t.predict(now) for t in ts])
        cx, cy, bw = (B[:, 0] + B[:, 2]) / 2, (B[:, 1] + B[:, 3]) / 2, B[:, 2] - B[:, 0]
        reach = np.maximum(bw[:, None], bw[None]) * 1.2
        close = (np.abs(cx[:, None] - cx[None]) < reach) & (np.abs(cy[:, None] - cy[None]) < reach)
        np.fill_diagonal(close, False)
        ids = np.array([t.id for t in ts])
        for i, t in enumerate(ts):
            near = set(ids[close[i]].tolist())
            # people standing side by side stay neighbours for a long time: only a NEW neighbour
            # can take over the box, so a packed assembly is not re-checked over and over
            if t.status == "confirmed" and near - t.near:
                t.suspect = True
            t.near = near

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
        # an assembly is far from the camera: look at the frame in more detail. On an HD camera use
        # up to 1280 px, and step down by itself when this computer cannot keep up.
        if self.mode != "activity":
            return int(self.cfg["det_size"])
        base = max(int(self.cfg["det_size"]), int(self.cfg.get("activity_det_size", 640)))
        if not self.cfg.get("activity_auto_detail", True):
            return base
        fw = self.last_frame.shape[1] if self.last_frame is not None else 1280
        steps = [z for z in (640, 960, 1280) if z >= base and z <= max(fw, base)] or [base]
        self._detail = min(self._detail, len(steps) - 1)
        now = time.time()
        if now - self._detail_t > 2.0:
            self._detail_t = now
            if self.det_ms > 90 and self._detail > 0:
                self._detail -= 1
                self._detail_cap = self._detail    # too slow here: do not try that size again
            elif self.det_ms < 45 and self._detail < min(len(steps) - 1, self._detail_cap):
                self._detail += 1
        return steps[self._detail]

    def _min_face(self) -> float:
        if self.mode == "activity":
            return min(float(self.cfg["min_face"]), float(self.cfg.get("activity_min_face", 40)))
        return float(self.cfg["min_face"])

    def _min_sharp(self) -> float:
        # people walking past are a little motion-blurred; ArcFace still copes, and the
        # multi-frame vote keeps a soft frame from naming the wrong person
        if self.mode == "activity":
            return min(float(self.cfg["min_sharpness"]), float(self.cfg.get("activity_min_sharpness", 10)))
        return float(self.cfg["min_sharpness"])

    def set_session(self, session):
        with self.lock:
            self.session = session
            for t in self.tracks.values():
                t.attended = None

    # ------------------------------------------------------------------ recognition
    def _maybe_recognise(self, t: Track, frame, now):
        if t.pending:
            return
        interval = 1.0 if t.status == "confirmed" else (1.5 if t.status == "unknown" else 0.1)
        if t.suspect:
            interval = 0.3
        if not t.verified and t.misses:
            interval = min(0.5 * 2 ** t.misses, 8.0)      # probably not a face: look less and less often
        rec_due = now - t.last_rec >= interval
        emo_due = self._emotion_on() and t.verified and now - t.last_emo >= 0.35
        if not (rec_due or emo_due):
            return
        f = Face(bbox=t.bbox.copy(), score=t.det, kps=t.kps)
        q = face_quality(frame, f)
        q["ok"] = (q["size"] >= self._min_face() and q["sharp"] >= self._min_sharp()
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
        with self._req_cv:
            # replace any older waiting request of this face: the newest frame is the best one
            old = self._req.get(t.id)
            if old is not None:
                crop = crop or old[1]
                ecrop = ecrop if ecrop is not None else old[3]
            self._req[t.id] = (t, crop, q, ecrop)
            self._req_cv.notify()

    @staticmethod
    def _priority(req) -> tuple:
        """Lower = served first: unnamed faces that are nearly settled, then faces never
        looked at, then bigger (closer) ones. Confirmed faces only re-check when idle."""
        t, crop, q, _ = req
        rank = {"detecting": 0, "verifying": 0, "unknown": 1, "confirmed": 2}.get(t.status, 0)
        if t.suspect:
            rank = 0                              # its name may be stale: never starve this check
        if crop is None:
            rank = 3                              # mood-only request
        elif not t.verified:
            rank = 1                              # perhaps not a face at all: certain faces first
        if t.suspect:
            step = 1
        elif 1 <= t.recs <= 5 and t.score >= 0.28:
            step = 0          # one more look will probably settle it: finish before starting others
        else:
            step = 1 + t.recs
        return (rank, step, -float(q.get("size", 0)))

    def _next_batch(self, size: int = 8) -> list:
        with self._req_cv:
            while self.running and not self._req:
                self._req_cv.wait(0.5)
            reqs = sorted(self._req.values(), key=self._priority)[:size]
            for r in reqs:
                self._req.pop(r[0].id, None)
            self.backlog = len(self._req)
        now = time.time()
        busy = self.backlog > 0 and self.mode != "smile"
        out = []
        for t, crop, q, ecrop in reqs:
            t.pending = True
            if crop is not None:
                t.last_rec = now
            if ecrop is not None:
                t.last_emo = now
                if busy and crop is not None:
                    ecrop = None                  # crowd: names first, mood can wait
            out.append((t, crop, q, ecrop))
        return out

    def _rec_worker(self):
        """Embeds queued faces in batches (one ONNX call for everyone in view)."""
        while self.running:
            batch = self._next_batch()
            if not batch:
                continue
            try:
                rec = []
                for b in batch:
                    if b[1] is None:
                        continue
                    aligned = self._prepare(b[0], *b[1], b[2])
                    if aligned is not None:
                        rec.append((b[0], aligned, b[2], b[3]))
                if rec:
                    self._recognise(rec)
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

    def _recognise(self, rec: list):
        """Two models take turns. The quicker one looks at every face; when it is clearly sure the
        face is done. The other one is only asked about the rest (far away, blurred, look-alikes),
        and the two scores are averaged: their mistakes differ, so wrong names drop out."""
        t0 = time.time()
        with self.lock:
            model, second = self.recognizer, self.second
        # the second model can only go first once (nearly) everyone was analysed with it
        lead = 1 if second is not None and self.second_first and self.gallery.second_ready else 0
        models = (model, second)
        crops = [b[1] for b in rec]
        embs = [[None, None] for _ in rec]
        for e, v in zip(embs, models[lead].embed_aligned(crops, flip=False)):
            e[lead] = v
        if second is not None:
            ask = [i for i, b in enumerate(rec) if not self._clear(b[0], embs[i], b[2], lead)]
            if ask:
                other = 1 - lead
                for i, v in zip(ask, models[other].embed_aligned([crops[i] for i in ask], flip=False)):
                    embs[i][other] = v
                self.second_runs += len(ask)
        self.served += len(rec)
        self.rec_ms = 0.8 * self.rec_ms + 0.2 * (time.time() - t0) * 1000 / len(rec)
        for (t, _, q, _), e in zip(rec, embs):
            with self.lock:
                if self.recognizer is model:         # not while the admin is switching models
                    self._vote(t, e, q, lead)

    def _clear(self, t: Track, e, q, lead: int) -> bool:
        """Is the first model's answer good enough by itself?"""
        m = self.gallery.match(e[0], emb2=e[1])
        if not m:
            return True                              # nobody enrolled: nothing to ask
        s1, s2, th = m[0][1], m[1][1] if len(m) > 1 else 0.0, float(self.cfg["match_threshold"])
        if t.status == "confirmed" and t.pid == m[0][0] and s1 >= th + 0.05:
            return True                              # routine re-check of a named face
        if s1 >= th + 0.1 and s1 - s2 >= 0.15:
            return True
        if self.backlog > 0:
            # others are waiting: a second frame helps more than a second opinion on the first one,
            # and a face that resembles nobody is a stranger for both models
            return t.recs < 1 or s1 < th - 0.1
        return s1 < th - 0.15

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
                t.misses = min(t.misses + 1, 6)
                return None
            t.verified, t.misses = True, 0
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

    def _min_margin(self) -> float:
        """How far the best person must be ahead of the runner-up.

        Measured with 3,000 enrolled people (LFW: 500 of them and 500 strangers, 30-100 px faces):
        a stranger's best score stays under 0.35 in 99% of cases and is close to the runner-up, so a
        wider margin keeps wrong names out. A higher threshold instead lost 10% of far-away faces."""
        margin = float(self.cfg["margin"])
        if self.cfg.get("auto_threshold", True) and len(self.gallery.persons) > 300:
            margin = max(margin, 0.08)
        return margin

    def _taken(self, t: Track, pid: str, score: float) -> bool:
        """One person cannot stand in two places: when another face in view already has this name,
        only the better match keeps it (look-alikes, brothers and sisters, twins)."""
        now = time.time()
        for o in self.tracks.values():
            if o is t or o.pid != pid or o.status != "confirmed" or now - o.last_seen > 0.3:
                continue
            if abs(o.last_seen - t.last_seen) > 0.15 or iou(o.raw, t.raw) > 0.3:
                continue                             # same face seen twice, not two people
            if score > o.score + 0.05:
                o.reset_identity()
                return False
            return True
        return False

    def _vote(self, t: Track, embs, q, lead: int = 0):
        cfg = self.cfg
        th, unk, margin = float(cfg["match_threshold"]), float(cfg["unknown_threshold"]), self._min_margin()
        need = int(cfg["confirm_votes"])
        raw = self.gallery.match(embs[0], emb2=embs[1])
        if not raw:
            # gallery is empty (first start, or still analysing photos): we cannot tell who this
            # is yet, so don't call staff "strangers" and fill the stranger log with them
            return
        t.recs += 1
        emb = embs[lead]
        if t.last_emb is not None and t.last_emb[0] == lead:
            cos = float(emb @ t.last_emb[1])
            same = (second_score(cos) if lead else cos) >= 0.3
        else:
            same = True
        if not same and t.status in ("confirmed", "unknown") and raw[0][0] != t.pid:
            # in a crowd one person can walk in front of another and the box "jumps" to them:
            # the face under this box is no longer the one we named, so start over
            t.reset_identity()
        weight = float(np.clip(q.get("size", 60) / 112.0, 0.2, 1.0)) * (0.5 + 0.5 * float(q.get("frontal", 1)))
        for slot in (lead, 1 - lead):
            if embs[slot] is not None:
                t.fuse(slot, embs[slot], weight)
        fused = [t.fused_unit(0), t.fused_unit(1)]
        matches = self.gallery.match(fused[0], emb2=fused[1])
        s1 = matches[0][1] if matches else 0.0
        s2 = matches[1][1] if len(matches) > 1 else 0.0
        pid = matches[0][0] if matches else None
        t.last_emb = (lead, emb)
        t.suspect = False
        if pid and pid != t.pid and s1 >= th and self._taken(t, pid, s1):
            t.votes.append("?")
            t.candidate = None
            if t.status != "confirmed":
                t.status, t.score = "verifying", s1
            return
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
        crowd = self.mode == "activity"
        # one very clear look is enough in a crowd; two agreeing looks when the fused score is good
        clear = (crowd and pid == (top[0][0] if top else None) and s1 >= max(0.52, th + 0.07) and s1 - s2 >= 0.2)
        strong = clear or (crowd and bool(top) and top[0][1] >= 2 and pid == top[0][0] and s1 >= th + 0.06)
        strong = strong or bool(top) and top[0][1] >= 2 and np.mean(t.scores.get(top[0][0], [0])[-2:]) >= 0.6
        if top and (top[0][1] >= need or strong):
            best = top[0][0]
            if t.status != "confirmed" or t.pid != best:
                t.status, t.pid = "confirmed", best
                t.counted = False
            sc = t.scores.get(best, [s1])
            t.score = min(1.0, float(np.mean(sc[-need:])))
            # learn only from unambiguous, well-established identities so a look-alike can never
            # slowly "teach" the gallery the wrong face
            if (cfg.get("adaptive_learning") and pid == best and s1 > 0.55 and (s1 - s2) >= 0.15
                    and embs[0] is not None and float(embs[0] @ fused[0]) > 0.7
                    and top[0][1] >= need and q.get("frontal", 0) > 0.6 and q.get("size", 0) > 90):
                self.gallery.learn(best, embs[0], embs[1])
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
        self._snap_n = (getattr(self, "_snap_n", 0) + 1) % 10000      # several people in one millisecond
        fn = f"{prefix}_{int(time.time() * 1000)}_{self._snap_n}.jpg"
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
            lead, emb = t.last_emb
            for ts, (ld, e) in self.recent_unknowns:
                cos = float(e @ emb) if ld == lead else 0.0
                if now - ts < 600 and (second_score(cos) if lead else cos) > 0.45:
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
            if self.refiner is not None:             # same accurate landmarks as photos and live view
                f = refine_face(self.refiner, frame, f.bbox)
            if f is None or not kps_plausible(f.kps, f.bbox):
                continue
            q = face_quality(frame, f)
            if q["size"] < 70 or q["sharp"] < 20 or q["frontal"] < 0.3:
                continue
            crop = [align_face(frame, f.kps)]
            e = self.recognizer.embed_aligned(crop)[0]
            if embs and float(e @ embs[0][0]) < 0.4:
                continue                             # someone else stepped in front of the camera
            # prefer variety (pose/expression); after half the time accept anything decent
            limit = 0.95 if time.time() < t_end - timeout / 2 else 1.01
            if embs and max(float(e @ x[0]) for x in embs) > limit:
                continue
            e = (e, self.second.embed_aligned(crop)[0] if self.second is not None else None)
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
        self._hd_failed = False   # this camera is too slow (or shows nothing) in Full HD
        self.lock = threading.Lock()
        self._gen = 0             # bumped on every start/stop: threads of an older run end themselves

    def start(self):
        if self.running:
            return
        self.running = True
        self._gen += 1
        self._hd_failed = False
        self.error = None
        for fn, name in ((self._reader, "cam-reader"), (self._worker, "cam-worker")):
            threading.Thread(target=fn, args=(self._gen,), daemon=True, name=name).start()

    def stop(self):
        """The reader thread closes the camera itself: releasing it from here while a read is in
        progress can crash the whole program."""
        self.running = False
        self._gen += 1
        t_end = time.time() + 3
        while self.cap is not None and time.time() < t_end:
            time.sleep(0.05)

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
            w, h = int(self.cfg.get("camera_width", 1280)), int(self.cfg.get("camera_height", 720))
            if src.isdigit() and self.cfg.get("camera_hd", True) and not self._hd_failed:
                if w * h < 1920 * 1080:
                    w, h = 1920, 1080             # more pixels per face = faces farther away
                if os.name == "nt":               # USB cameras only reach 30 fps in Full HD as MJPG
                    cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, w)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, h)
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        return cap

    def _reader(self, gen):
        prev, t_end = getattr(self, "_reader_thread", None), time.time() + 10
        while prev is not None and prev.is_alive() and time.time() < t_end:
            time.sleep(0.05)                          # the old run still holds the camera
        self._reader_thread = threading.current_thread()
        try:
            self._read_loop(gen)
        finally:
            cap, self.cap = self.cap, None
            if cap is not None:
                cap.release()

    def _read_loop(self, gen):
        fails = 0
        n_ok, t_open = 0, time.time()
        while self._gen == gen:
            if self.cap is None or not self.cap.isOpened():
                self.cap = self._open()
                n_ok, t_open = 0, time.time()
                if not self.cap.isOpened():
                    self.error = f"เปิดกล้อง '{self.cfg.get('camera_source')}' ไม่ได้ - ลองเปลี่ยนเลขกล้องหรือใช้โหมดกล้องผ่านเบราว์เซอร์"
                    if sys.platform == "darwin":
                        self.error += (" · Mac: เปิด System Settings → Privacy & Security → Camera"
                                       " แล้วอนุญาตให้ Terminal ใช้กล้อง จากนั้นปิดแล้วเปิดโปรแกรมใหม่")
                    time.sleep(2)
                    continue
                self.error = None
            ok, frame = self.cap.read()
            n_ok += bool(ok)
            took = time.time() - t_open
            if not self._hd_failed and 5 < took < 8 and self.cfg.get("camera_hd", True) \
                    and str(self.cfg.get("camera_source", "0")).strip().isdigit() and n_ok / took < 8:
                print(f"[camera] Full HD ได้เพียง {n_ok / took:.0f} ภาพ/วินาที - กลับไปใช้ความละเอียดปกติ")
                self._hd_failed = True
                self.cap.release()
                self.cap = None
                continue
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

    def _worker(self, gen):
        last = 0
        while self._gen == gen:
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
