"""Face gallery: turns cached staff photos into identity embeddings and matches faces."""
from __future__ import annotations

import hashlib
import io
import json
import os
import threading
import time

import cv2
import numpy as np

from .drive_sync import parse_person
from .engine import align_face, imwrite
from .roster import describe

try:
    from PIL import Image, ImageOps
except ImportError:  # pragma: no cover
    Image = None


def read_image(path_or_bytes) -> np.ndarray | None:
    """Read an image honouring EXIF rotation; returns BGR uint8."""
    try:
        if Image is not None:
            im = Image.open(io.BytesIO(path_or_bytes) if isinstance(path_or_bytes, (bytes, bytearray))
                           else path_or_bytes)
            im = ImageOps.exif_transpose(im).convert("RGB")
            arr = cv2.cvtColor(np.asarray(im), cv2.COLOR_RGB2BGR)
        else:
            if isinstance(path_or_bytes, (bytes, bytearray)):
                arr = cv2.imdecode(np.frombuffer(path_or_bytes, np.uint8), cv2.IMREAD_COLOR)
            else:
                arr = cv2.imdecode(np.fromfile(path_or_bytes, np.uint8), cv2.IMREAD_COLOR)
    except Exception:
        return None
    if arr is None:
        return None
    h, w = arr.shape[:2]
    m = max(h, w)
    if m > 1600:  # keep enrollment fast
        s = 1600 / m
        arr = cv2.resize(arr, (int(w * s), int(h * s)), interpolation=cv2.INTER_AREA)
    return arr


# The two recognition models score on different scales. Scores of the second one are mapped onto the
# ArcFace scale and the average is stretched a little, so that one threshold (0.40) means the same
# risk everywhere. Measured on LFW with 3,000 enrolled people: the best wrong pair in a million is
# ~0.35 for each model alone and for the pair.
SECOND_SCALE, SECOND_SHIFT, PAIR_SCALE = 1.25, 0.05, 1.08


def second_score(cos):
    return SECOND_SCALE * cos + SECOND_SHIFT


def face_thumb(img: np.ndarray, bbox, size: int = 240) -> np.ndarray:
    x1, y1, x2, y2 = [float(v) for v in bbox]
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    s = max(x2 - x1, y2 - y1) * 1.6
    x1, y1 = int(max(cx - s / 2, 0)), int(max(cy - s / 2 - s * 0.05, 0))
    x2, y2 = int(min(cx + s / 2, img.shape[1])), int(min(cy + s / 2, img.shape[0]))
    crop = img[y1:y2, x1:x2]
    if crop.size == 0:
        crop = img
    h, w = crop.shape[:2]
    m = min(h, w)
    crop = crop[(h - m) // 2:(h - m) // 2 + m, (w - m) // 2:(w - m) // 2 + m]
    return cv2.resize(crop, (size, size), interpolation=cv2.INTER_AREA)


class Gallery:
    """Persons + embeddings. Embeddings are cached per photo so re-syncs are incremental."""

    def __init__(self, data_dir: str, model_tag: str):
        self.dir = os.path.join(data_dir, "gallery")
        self.faces_dir = os.path.join(data_dir, "faces")
        os.makedirs(self.dir, exist_ok=True)
        os.makedirs(self.faces_dir, exist_ok=True)
        self.model_tag = model_tag
        self.lock = threading.RLock()
        self.persons: dict[str, dict] = {}
        self.photo_cache: dict[str, dict] = {}     # photo id -> {key, pid, emb(list), bbox, ...}
        self.adaptive: dict[str, list] = {}        # pid -> list of embeddings learned live
        self._matrix = np.zeros((0, 512), np.float32)
        self._owners: list[str] = []
        self._centroids = np.zeros((0, 512), np.float32)
        self._centroid_ids: list[str] = []
        self._owner_idx = np.zeros(0, np.int64)
        self._matrix2 = np.zeros((0, 512), np.float32)      # second model, zero row = not analysed yet
        self._has2 = np.zeros(0, bool)
        self._centroids2 = np.zeros((0, 512), np.float32)
        self._cent_has2 = np.zeros(0, bool)
        self.adaptive2: dict[str, list] = {}       # same order as adaptive, None = no second embedding
        self._save_lock = threading.Lock()
        self._dirty = False                        # learned samples not written to disk yet
        self.roster = None                         # roster.Roster, set by the app (class / subject group)
        self.load()

    # ------------------------------------------------------------------ persistence
    @property
    def _file(self):
        return os.path.join(self.dir, f"gallery_{self.model_tag}.npz")

    def load(self):
        with self.lock:
            pj = os.path.join(self.dir, "persons.json")
            if os.path.exists(pj):
                try:
                    with open(pj, encoding="utf-8") as fh:
                        self.persons = json.load(fh)
                except (OSError, ValueError) as e:      # cut short by a power failure: rebuilt below
                    print("[gallery] persons.json unreadable, rebuilding:", e)
                    self.persons = {}
            self.photo_cache, self.adaptive, self.adaptive2 = {}, {}, {}
            if os.path.exists(self._file):
                try:
                    z = np.load(self._file, allow_pickle=False)
                    meta = json.loads(str(z["meta"]))
                    embs = z["embs"]
                    embs2 = z["embs2"] if "embs2" in z.files else None
                    for i, m in enumerate(meta["photos"]):
                        m["emb"] = embs[i] if m.get("has_emb") else None
                        m["emb2"] = embs2[i] if embs2 is not None and m.get("has_emb2") else None
                        self.photo_cache[m["id"]] = m
                    if "adaptive" in z.files:
                        ad = z["adaptive"]
                        for i, pid in enumerate(meta.get("adaptive_owners", [])):
                            self.adaptive.setdefault(pid, []).append(ad[i])
                            e2 = z["adaptive2"][i] if "adaptive2" in z.files else None
                            self.adaptive2.setdefault(pid, []).append(e2 if e2 is not None and e2.any() else None)
                except Exception as e:  # noqa: BLE001
                    print("[gallery] load failed:", e)
            if self.photo_cache and not self.persons:
                self._rebuild_persons()
            self._rebuild()

    def save(self):
        """Snapshot under the lock, write outside it: recognition never waits for the disk."""
        with self._save_lock:
            with self.lock:
                persons = json.dumps(self.persons, ensure_ascii=False, indent=1)
                photos, embs, embs2 = [], [], []
                zero = np.zeros(512, np.float32)
                for m in self.photo_cache.values():
                    mm = {k: v for k, v in m.items() if k not in ("emb", "emb2")}
                    mm["has_emb"], mm["has_emb2"] = m.get("emb") is not None, m.get("emb2") is not None
                    photos.append(mm)
                    embs.append(m["emb"] if mm["has_emb"] else zero)
                    embs2.append(m["emb2"] if mm["has_emb2"] else zero)
                ad_owners, ad, ad2 = [], [], []
                for pid, lst in self.adaptive.items():
                    second = self.adaptive2.get(pid, [])
                    for i, e in enumerate(lst):
                        e2 = second[i] if i < len(second) else None
                        ad_owners.append(pid)
                        ad.append(e)
                        ad2.append(e2 if e2 is not None else zero)
                target = self._file
                self._dirty = False
            arr = lambda x: np.array(x, np.float32).reshape(-1, 512)  # noqa: E731
            pj = os.path.join(self.dir, "persons.json")
            with open(pj + ".tmp", "w", encoding="utf-8") as fh:
                fh.write(persons)
            os.replace(pj + ".tmp", pj)
            tmp = target + ".tmp.npz"
            np.savez(tmp, meta=np.array(json.dumps({"photos": photos, "adaptive_owners": ad_owners}, ensure_ascii=False)),
                     embs=arr(embs), embs2=arr(embs2), adaptive=arr(ad), adaptive2=arr(ad2))
            os.replace(tmp, target)

    def flush(self):
        """Write what was learned live, if anything."""
        if self._dirty:
            self.save()

    # ------------------------------------------------------------------ enrollment
    def enroll_from_cache(self, engine, items: list[dict], progress) -> dict:
        """items: PhotoCache.items(). Only new/changed photos are processed."""
        t0 = time.time()
        if not items and sum(1 for k in self.photo_cache if not k.startswith("cam:")) > 20:
            # an unplugged disk or a renamed folder looks exactly like "every photo was deleted"
            raise RuntimeError("ไม่พบรูปในโฟลเดอร์เลย - ตรวจว่าโฟลเดอร์หรือไดรฟ์ยังอยู่ (ข้อมูลใบหน้าเดิมยังเก็บไว้ครบ)")
        second = getattr(engine, "second", None) is not None
        seen_ids = set()
        todo = []
        for it in items:
            seen_ids.add(it["id"])
            c = self.photo_cache.get(it["id"])
            if not c or c.get("key") != it.get("key") or c.get("model") != self.model_tag:
                todo.append(it)
            elif second and c.get("emb") is not None and c.get("emb2") is None and not c.get("no_emb2"):
                todo.append(it)                # analysed before the second model was installed
        with self.lock:
            # remember analysed photos by content so a renamed / moved file is not analysed again
            by_sha = {m["sha1"]: m for m in self.photo_cache.values()
                      if m.get("sha1") and m.get("model") == self.model_tag}
            removed = [k for k in self.photo_cache if k not in seen_ids and not k.startswith("cam:")]
            for fid in removed:
                del self.photo_cache[fid]
        if not todo and not removed:
            return {"processed": 0, "reused": 0, "no_face": [], "persons": len(self.persons), "changed": False}
        progress(phase="enroll", total=len(todo), done=0,
                 message=f"🧠 สร้างลายเซ็นใบหน้า {len(todo)} รูป ...")
        noface, reused, unread = [], 0, 0
        for i, it in enumerate(todo, 1):
            info = parse_person(it["name"], it.get("path", []))
            try:
                with open(it["local"], "rb") as fh:
                    raw = fh.read()
            except OSError as ex:
                # locked by another program or still being copied: keep what we had, try next scan
                print("[gallery] cannot read", it["name"], ex)
                unread += 1
                continue
            sha = hashlib.sha1(raw).hexdigest() if raw else ""
            entry = {"id": it["id"], "key": it.get("key"), "model": self.model_tag, "sha1": sha,
                     "pid": info["pid"], "name": info["name"], "code": info["code"],
                     "dept": info["dept"], "file": it["name"], "emb": None,
                     "folders": list(it.get("path", [])), "klass": info.get("klass", "")}
            old = by_sha.get(sha)
            prev = self.photo_cache.get(it["id"])
            if old is None and prev and prev.get("key") == "moved" and prev.get("model") == self.model_tag:
                old = prev
            img = None
            if old is not None and old.get("emb") is not None:
                for k in ("emb", "emb2", "no_emb2", "det", "bbox", "face_px", "thumb"):
                    if k in old:
                        entry[k] = old[k]
                reused += 1
                if second and entry.get("emb2") is None and not entry.get("no_emb2"):
                    im2 = read_image(raw)
                    face, im2 = engine.find_main_face(im2) if im2 is not None else (None, None)
                    if face is not None:
                        entry["emb2"] = engine.second.embed_aligned([align_face(im2, face.kps)])[0]
                    else:
                        entry["no_emb2"] = True
            else:
                img = read_image(raw) if raw else None
            if img is not None:
                face, img = engine.find_main_face(img)
                if face is not None:
                    engine.embed(img, [face])
                    entry.update(emb=face.embedding, emb2=face.embedding2, det=round(face.score, 3),
                                 bbox=[round(float(v), 1) for v in face.bbox],
                                 face_px=int(min(face.width, face.height)))
                    tp = os.path.join(self.faces_dir, hashlib.md5(it["id"].encode()).hexdigest()[:16] + ".jpg")
                    imwrite(tp, face_thumb(img, face.bbox))
                    entry["thumb"] = os.path.basename(tp)
            if entry["emb"] is None:
                noface.append(it["name"])
            with self.lock:
                self.photo_cache[it["id"]] = entry
            el = time.time() - t0
            eta = el / i * (len(todo) - i)
            progress(done=i, message=f"🧠 วิเคราะห์ใบหน้า {i}/{len(todo)} · {entry['name']} · เหลือ ~{eta:.0f} วิ")
            if i % 25 == 0:
                self._rebuild_persons()
                if i % 100 == 0:          # thousands of students: don't rewrite the cache too often
                    self.save()
        self._rebuild_persons()
        self.save()
        return {"processed": len(todo) - reused - unread, "unread": unread, "reused": reused, "no_face": noface,
                "persons": len(self.persons), "changed": True}

    def rekey(self, moved: dict):
        """Photos that moved from Drive ids to local-folder ids keep their embeddings."""
        if not moved:
            return
        with self.lock:
            for old_id, new_id in moved.items():
                m = self.photo_cache.pop(old_id, None)
                if m is not None and new_id not in self.photo_cache:
                    m["id"], m["key"] = new_id, "moved"      # key refreshed on next scan via sha1
                    self.photo_cache[new_id] = m

    def add_camera_samples(self, pid: str, name: str, dept: str, embs: list, thumb_img=None):
        """Enroll / reinforce a person from the live camera."""
        with self.lock:
            ts = int(time.time() * 1000)
            for j, e in enumerate(embs):
                e, e2 = e if isinstance(e, tuple) else (e, None)
                fid = f"cam:{pid}:{ts}:{j}"
                self.photo_cache[fid] = {"id": fid, "key": fid, "model": self.model_tag, "pid": pid,
                                         "name": name, "code": "", "dept": dept, "file": "camera",
                                         "emb": np.asarray(e, np.float32),
                                         "emb2": None if e2 is None else np.asarray(e2, np.float32)}
            if thumb_img is not None:
                fn = f"cam_{hashlib.md5(pid.encode()).hexdigest()[:10]}_{ts}.jpg"
                imwrite(os.path.join(self.faces_dir, fn), thumb_img)
                self.photo_cache[f"cam:{pid}:{ts}:0"]["thumb"] = fn
        self._rebuild_persons()
        self.save()

    def remove_person_camera_samples(self, pid: str):
        with self.lock:
            for k in [k for k, v in self.photo_cache.items() if k.startswith("cam:") and v["pid"] == pid]:
                del self.photo_cache[k]
            self.adaptive.pop(pid, None)
            self.adaptive2.pop(pid, None)
        self._rebuild_persons()
        self.save()

    def _rebuild_persons(self):
        with self.lock:
            old = self.persons
            persons: dict[str, dict] = {}
            by_pid: dict[str, list] = {}
            for m in self.photo_cache.values():
                by_pid.setdefault(m["pid"], []).append(m)
                p = persons.setdefault(m["pid"], {
                    "pid": m["pid"], "name": m["name"], "code": m.get("code", ""),
                    "dept": m.get("dept", ""), "photos": 0, "faces": 0, "thumb": None,
                    "outliers": [], "no_face": []})
                p["photos"] += 1
                if m.get("code") and (not p["code"] or len(m["code"]) < len(p["code"])):
                    p["code"] = m["code"]
                if m.get("dept") and not p["dept"]:
                    p["dept"] = m["dept"]
                if m.get("emb") is not None:
                    p["faces"] += 1
                    # prefer the main (non "(n)") photo, then the biggest face as the avatar
                    score = (0 if "(" in m.get("file", "") else 1e6) + m.get("face_px", 0)
                    if m.get("thumb") and score > p.get("_tscore", -1):
                        p["thumb"], p["_tscore"] = m["thumb"], score
                else:
                    p["no_face"].append(m.get("file", ""))
            # outlier detection: photos that don't look like the rest of the person's photos
            for pid, p in persons.items():
                ms = [m for m in by_pid.get(pid, []) if m.get("emb") is not None]
                if len(ms) >= 3:
                    E = np.stack([m["emb"] for m in ms])
                    c = E.mean(0)
                    c /= np.linalg.norm(c) + 1e-9
                    sims = E @ c
                    for m, s in zip(ms, sims):
                        m["outlier"] = bool(s < 0.35)
                        if m["outlier"]:
                            p["outliers"].append(m.get("file", ""))
                else:
                    for m in ms:
                        m["outlier"] = False
                p.pop("_tscore", None)
                prev = old.get(pid, {})
                for k in ("enabled", "note", "nickname"):
                    if k in prev:
                        p[k] = prev[k]
                p.setdefault("enabled", True)
                self._describe(p, by_pid.get(pid, []))
            # keep manual-only persons that still exist
            self.persons = dict(sorted(persons.items(), key=lambda kv: (kv[1]["dept"], kv[1]["code"].zfill(6), kv[1]["name"])))
            self._rebuild()

    def _describe(self, p: dict, photos: list):
        """Attach role + class (students) or subject group + position (staff) from the roster."""
        folders = next((m.get("folders") for m in photos if m.get("folders")), []) or []
        klass = next((m.get("klass") for m in photos if m.get("klass")), "")
        if not klass and "@" in p["pid"]:
            klass = p["pid"].split("@", 1)[1].replace("-", "/")
        rec = self.roster.lookup(p["name"], klass) if self.roster is not None else None
        p.update(describe(p, rec, folders or ([klass] if klass else [])))
        p["in_roster"] = rec is not None

    def refresh_roster(self):
        """Roster changed: re-label everyone (no face analysis needed)."""
        with self.lock:
            by_pid: dict[str, list] = {}
            for m in self.photo_cache.values():
                by_pid.setdefault(m["pid"], []).append(m)
            for pid, p in self.persons.items():
                self._describe(p, by_pid.get(pid, []))
        self.save()

    def _rebuild(self):
        with self.lock:
            embs, embs2, owners = [], [], []
            for m in self.photo_cache.values():
                if m.get("emb") is None or m.get("outlier"):
                    continue
                if not self.persons.get(m["pid"], {}).get("enabled", True):
                    continue
                embs.append(m["emb"])
                embs2.append(m.get("emb2"))
                owners.append(m["pid"])
            for pid, lst in self.adaptive.items():
                if pid in self.persons and self.persons[pid].get("enabled", True):
                    second = self.adaptive2.get(pid, [])
                    for i, e in enumerate(lst):
                        embs.append(e)
                        embs2.append(second[i] if i < len(second) else None)
                        owners.append(pid)
            self._matrix = np.array(embs, np.float32).reshape(-1, 512)
            self._has2 = np.array([e is not None for e in embs2], bool)
            zero = np.zeros(512, np.float32)
            self._matrix2 = np.array([zero if e is None else e for e in embs2], np.float32).reshape(-1, 512)
            self._owners = owners
            ids = sorted(set(owners))
            pos = {pid: i for i, pid in enumerate(ids)}
            self._owner_idx = np.array([pos[o] for o in owners], np.int64)

            def centroids(mat):
                c = np.zeros((len(ids), 512), np.float32)
                if ids:
                    np.add.at(c, self._owner_idx, mat)
                    c /= np.linalg.norm(c, axis=1, keepdims=True) + 1e-9
                return c
            self._centroids, self._centroids2 = centroids(self._matrix), centroids(self._matrix2)
            self._cent_has2 = np.zeros(len(ids), bool)
            self._cent_has2[self._owner_idx[self._has2]] = True
            self._centroid_ids = ids

    # ------------------------------------------------------------------ matching
    @property
    def second_ready(self) -> bool:
        """Enough people analysed with the second model for it to look at faces first."""
        h = self._cent_has2
        return len(h) > 0 and float(h.mean()) >= 0.98

    def match(self, emb: np.ndarray | None, topk: int = 3, emb2: np.ndarray | None = None) -> list[tuple[str, float]]:
        """Return [(pid, score)] best first. Score blends best single photo + centroid, and both
        recognition models when both embeddings are given."""
        with self.lock:
            if self._matrix.shape[0] == 0 or (emb is None and emb2 is None):
                return []

            # vectorised: thousands of students x several photos must stay fast with a crowd in view
            def blend(mat, mat2, has2):
                s1 = mat @ emb if emb is not None else None
                if emb2 is None:
                    return s1
                s2 = second_score(mat2 @ emb2)
                if s1 is None:
                    return np.where(has2, s2, -1.0)
                return np.where(has2, PAIR_SCALE * (s1 + s2) / 2, s1)
            sims = blend(self._matrix, self._matrix2, self._has2).astype(np.float32)
            best = np.full(len(self._centroid_ids), -1.0, np.float32)
            np.maximum.at(best, self._owner_idx, sims)
            score = 0.7 * best + 0.3 * blend(self._centroids, self._centroids2, self._cent_has2)
            k = min(topk, len(score))
            top = np.argpartition(-score, k - 1)[:k]
            top = top[np.argsort(-score[top])]
            return [(self._centroid_ids[i], float(score[i])) for i in top]

    def learn(self, pid: str, emb: np.ndarray, emb2: np.ndarray | None = None, max_per_person: int = 12) -> bool:
        """Adaptive learning: keep a few diverse, high-confidence live samples."""
        with self.lock:
            lst, lst2 = self.adaptive.setdefault(pid, []), self.adaptive2.setdefault(pid, [])
            if lst and max(float(e @ emb) for e in lst) > 0.88:
                return False
            lst2 += [None] * (len(lst) - len(lst2))
            lst.append(emb.astype(np.float32))
            lst2.append(None if emb2 is None else emb2.astype(np.float32))
            if len(lst) > max_per_person:
                lst.pop(0)
                lst2.pop(0)
            self._dirty = True
            self._rebuild()
        return True

    def reset_adaptive(self):
        with self.lock:
            self.adaptive, self.adaptive2 = {}, {}
            self._rebuild()
        self.save()

    def set_enabled(self, pid: str, enabled: bool):
        with self.lock:
            if pid in self.persons:
                self.persons[pid]["enabled"] = enabled
            self._rebuild()
        self.save()

    def similar_pairs(self, thresh: float = 0.55) -> list[dict]:
        """Different person ids whose faces look alike (possible duplicates / mislabels)."""
        with self.lock:
            C, ids = self._centroids, self._centroid_ids
            if len(ids) < 2:
                return []
            S = C @ C.T
        rows, cols = np.where(np.triu(S, 1) > thresh)
        out = [{"a": ids[i], "b": ids[j], "sim": round(float(S[i, j]), 3)} for i, j in zip(rows, cols)]
        return sorted(out, key=lambda d: -d["sim"])

    def stats(self) -> dict:
        with self.lock:
            return {"persons": len(self.persons), "embeddings": int(self._matrix.shape[0]),
                    "photos": len(self.photo_cache), "second": int(self._has2.sum()),
                    "adaptive": sum(len(v) for v in self.adaptive.values())}
