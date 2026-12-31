"""Staff photo sources.

The system always reads photos from a LOCAL folder (default: <app>/staff_photos).
Google Drive is only used to IMPORT new/changed photos into that folder, so nothing
is downloaded again on every start or sync.

Import methods (Settings):
  * public      : a Drive folder shared as "anyone with the link" - no setup needed.
  * apps_script : a Google Apps Script Web App (apps_script/Code.gs) - works for private
                  folders and also writes entry logs to the Google Sheet.
"""
from __future__ import annotations

import base64
import json
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, asdict

import requests

IMAGE_EXT = (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".jfif", ".heic")
UA = {"User-Agent": "Mozilla/5.0 FacePWK/1.0"}


@dataclass
class RemoteFile:
    id: str
    name: str
    path: list            # folder names from the root (excluding root)
    modified: str = ""
    size: int = 0
    mime: str = ""

    def key(self) -> str:
        return f"{self.id}:{self.modified}:{self.size}"


# --------------------------------------------------------------------------- names
_TITLE_RE = re.compile(r"^(ด\.ช\.|ด\.ญ\.|เด็กชาย|เด็กหญิง|ว่าที่\s*ร\.?\s*[ตทอ]\.?|ว่าที่ร้อยตรี|ดร\.|นางสาว|น\.ส\.|นาย|นาง|Mr\.?|Mrs\.?|Ms\.?|Miss)\s*")


def parse_person(filename: str, folders: list) -> dict:
    """'01นายวายุคล  จุลทัศน์ (5).jpg' -> code 01, name 'นายวายุคล จุลทัศน์'."""
    base = os.path.splitext(filename)[0] if filename.lower().endswith(IMAGE_EXT) else filename
    base = base.replace("_", " ").strip()
    m = re.match(r"^\s*(\d+)\s*[-.]?\s*(.*)$", base)
    code = ""
    if m:
        code, base = m.group(1), m.group(2)
    base = re.sub(r"\s*[\(\[]\s*\d+\s*[\)\]]\s*$", "", base)   # (5)
    base = re.sub(r"\s*-\s*\d+\s*$", "", base)                  # -2
    base = re.sub(r"\s+\d{1,2}$", "", base)                     # trailing ' 2'
    name = re.sub(r"\s+", " ", base).strip()
    bare = _TITLE_RE.sub("", name).strip()
    pid = re.sub(r"\s+", "", bare) or re.sub(r"\s+", "", name)
    dept = ""
    if folders:
        dept = folders[0]
        dept = re.sub(r"^\s*\d+\s*", "", dept)
        dept = re.sub(r"\s*[\(\[].*?[\)\]]\s*", " ", dept).strip()
    # students: same name can exist in two classes, so the class (from a folder such as
    # "ม.1-2") is part of the id. Staff ids stay as before.
    from .roster import class_from_folders
    klass = class_from_folders(folders or [])
    if klass and "/" in klass:
        pid = f"{pid}@{klass.replace('/', '-')}"      # no "/" in ids: they are used in URLs
    return {"pid": pid, "name": name, "code": code, "dept": dept, "klass": klass,
            "dept_folder": folders[0] if folders else ""}


def folder_id_from_url(s: str) -> str:
    s = (s or "").strip()
    m = re.search(r"/folders/([A-Za-z0-9_-]{10,})", s) or re.search(r"[?&]id=([A-Za-z0-9_-]{10,})", s)
    return m.group(1) if m else s


# --------------------------------------------------------------------------- sources
class AppsScriptSource:
    def __init__(self, url: str, token: str, folder_id: str):
        self.url, self.token, self.folder_id = url.strip(), token.strip(), folder_id

    def _get(self, **params):
        params["token"] = self.token
        r = requests.get(self.url, params=params, timeout=120, headers=UA)
        r.raise_for_status()
        try:
            data = r.json()
        except ValueError:
            raise RuntimeError("Apps Script ตอบกลับไม่ใช่ JSON - ตรวจสอบว่า Deploy เป็น Web app และสิทธิ์ 'Anyone'")
        if not data.get("ok"):
            raise RuntimeError(data.get("error") or "Apps Script error")
        return data

    def list_files(self) -> list[RemoteFile]:
        data = self._get(action="list", folder=self.folder_id)
        return [RemoteFile(id=f["id"], name=f["name"], path=f.get("path", []),
                           modified=f.get("modified", ""), size=int(f.get("size", 0) or 0),
                           mime=f.get("mime", "")) for f in data["files"]]

    def fetch(self, f: RemoteFile) -> bytes:
        try:
            return fetch_public(f.id)
        except Exception:
            data = self._get(action="file", id=f.id)
            return base64.b64decode(data["b64"])


class PublicFolderSource:
    def __init__(self, folder_id: str):
        self.folder_id = folder_id

    def list_files(self) -> list[RemoteFile]:
        import inspect

        import gdown
        kw = {"id": self.folder_id, "skip_download": True, "quiet": True,
              "remaining_ok": True, "use_cookies": False}
        params = inspect.signature(gdown.download_folder).parameters
        kw = {k: v for k, v in kw.items() if k in params}   # works with gdown 4.x - 6.x
        try:
            items = gdown.download_folder(**kw)
        except Exception as e:  # noqa: BLE001
            raise RuntimeError("อ่านโฟลเดอร์สาธารณะไม่ได้ - ตรวจสอบว่าแชร์แบบ 'ทุกคนที่มีลิงก์' "
                               f"หรือเปลี่ยนไปใช้โหมด Apps Script ({e})")
        out = []
        for it in items or []:
            parts = [p for p in re.split(r"[\\/]", it.path) if p]
            if not parts:
                continue
            out.append(RemoteFile(id=it.id, name=parts[-1], path=parts[:-1]))
        return out

    def fetch(self, f: RemoteFile) -> bytes:
        return fetch_public(f.id)


class LocalFolderSource:
    def __init__(self, root: str):
        self.root = root

    def list_files(self) -> list[RemoteFile]:
        if not os.path.isdir(self.root):
            raise RuntimeError(f"ไม่พบโฟลเดอร์ {self.root}")
        out = []
        for dirpath, dirs, files in os.walk(self.root):
            dirs[:] = [d for d in dirs if not d.startswith(".")]
            rel = os.path.relpath(dirpath, self.root)
            parts = [] if rel == "." else re.split(r"[\\/]", rel)
            for fn in files:
                if fn.lower().endswith(IMAGE_EXT):
                    p = os.path.join(dirpath, fn)
                    st = os.stat(p)
                    out.append(RemoteFile(id="local:" + os.path.relpath(p, self.root).replace("\\", "/"),
                                          name=fn, path=parts, modified=str(int(st.st_mtime)),
                                          size=st.st_size))
        return out

    def fetch(self, f: RemoteFile) -> bytes:
        with open(local_path(self.root, f.id), "rb") as fh:
            return fh.read()


def local_path(root: str, fid: str) -> str:
    return os.path.join(root, *fid[len("local:"):].split("/"))


def fetch_retry(source, f: "RemoteFile", tries: int = 4) -> bytes:
    """Google answers "too many requests" part-way through thousands of photos: wait and retry."""
    for n in range(tries):
        try:
            return source.fetch(f)
        except Exception:  # noqa: BLE001
            if n == tries - 1:
                raise
            time.sleep(2 * 2 ** n + (hash(f.id) % 10) / 10)
    raise RuntimeError("ดาวน์โหลดไม่สำเร็จ")


def fetch_public(file_id: str, size: int = 1600) -> bytes:
    """Download a link-shared Drive image. Thumbnail endpoint first (small + fast)."""
    urls = [f"https://drive.google.com/thumbnail?id={file_id}&sz=w{size}",
            f"https://drive.usercontent.google.com/download?id={file_id}&export=download&confirm=t"]
    last = None
    for u in urls:
        try:
            r = requests.get(u, timeout=60, headers=UA)
            ct = r.headers.get("content-type", "")
            if r.status_code == 200 and ct.startswith("image/") and len(r.content) > 1000:
                return r.content
            last = f"HTTP {r.status_code} {ct}"
        except requests.RequestException as e:
            last = str(e)
    raise RuntimeError(f"ดาวน์โหลดไม่สำเร็จ ({last})")


def make_drive_source(cfg: dict):
    """Source used by "import from Google Drive"."""
    mode = cfg.get("import_mode", "public")
    folder = folder_id_from_url(cfg.get("drive_folder", ""))
    if not folder:
        raise RuntimeError("ยังไม่ได้ใส่ลิงก์โฟลเดอร์ Google Drive")
    if mode == "apps_script":
        if not cfg.get("apps_script_url"):
            raise RuntimeError("ยังไม่ได้ใส่ URL ของ Apps Script ในหน้าตั้งค่า")
        return AppsScriptSource(cfg["apps_script_url"], cfg.get("apps_script_token", ""), folder)
    return PublicFolderSource(folder)


# --------------------------------------------------------------------------- local folder
_BAD = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def safe_name(name: str) -> str:
    name = _BAD.sub("_", name).strip().rstrip(".")
    return name or "photo"


def scan_local(root: str) -> list[dict]:
    """Photos in the local master folder, as items for Gallery.enroll_from_cache.
    Only os.stat is used here, so scanning hundreds of photos takes milliseconds."""
    if not root:
        raise RuntimeError("ยังไม่ได้กำหนดโฟลเดอร์รูปต้นฉบับ")
    os.makedirs(root, exist_ok=True)
    out = []
    for f in LocalFolderSource(root).list_files():
        out.append({"id": f.id, "name": f.name, "path": f.path, "key": f.key(),
                    "local": local_path(root, f.id)})
    return out


def _ext_for(data: bytes) -> str:
    if data[:4] == b"\x89PNG":
        return ".png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    return ".jpg"


def import_to_local(source, root: str, progress, old_cache: "PhotoCache | None" = None,
                    workers: int = 8) -> dict:
    """Copy NEW or CHANGED Drive photos into the local master folder (keeps the folder tree).
    Files already imported (same Drive id + modified time) or already present are skipped."""
    os.makedirs(root, exist_ok=True)
    state_path = os.path.join(root, ".drive_import.json")
    state = {}
    if os.path.exists(state_path):
        try:
            with open(state_path, encoding="utf-8") as fh:
                state = json.load(fh)
        except Exception:
            state = {}
    progress(phase="list", message="📂 กำลังอ่านรายชื่อไฟล์จาก Google Drive ...")
    files = [f for f in source.list_files()
             if f.name.lower().endswith(IMAGE_EXT) or f.mime.startswith("image/") or "." not in f.name[-6:]]
    todo, skipped = [], 0
    for f in files:
        rel = "/".join([safe_name(p) for p in f.path] + [safe_name(f.name)])
        prev = state.get(f.id)
        if prev and os.path.exists(local_path(root, "local:" + prev["rel"])) and prev.get("modified", "") == f.modified:
            skipped += 1
            continue
        if not prev and os.path.exists(local_path(root, "local:" + rel)):
            state[f.id] = {"rel": rel, "modified": f.modified}
            skipped += 1
            continue
        todo.append((f, rel))
    progress(phase="download", total=len(todo), done=0,
             message=f"⬇️ Drive มี {len(files)} รูป · มีในเครื่องแล้ว {skipped} · ต้องนำเข้าใหม่ {len(todo)}")
    errors, done, t0 = [], 0, time.time()
    lock = threading.Lock()
    moved = {}            # drive id -> new local id (lets the gallery keep old embeddings)

    def save_state():
        with open(state_path + ".tmp", "w", encoding="utf-8") as fh:
            json.dump(state, fh, ensure_ascii=False, indent=1)
        os.replace(state_path + ".tmp", state_path)

    def job(f: RemoteFile, rel: str):
        data = None
        old = (old_cache.manifest.get(f.id) if old_cache else None) or {}
        if old.get("local") and os.path.exists(old["local"]) and old.get("modified", "") == f.modified:
            with open(old["local"], "rb") as fh:           # reuse an earlier download
                data = fh.read()
        if data is None:
            data = fetch_retry(source, f)
        if not rel.lower().endswith(IMAGE_EXT):
            rel += _ext_for(data)
        dst = local_path(root, "local:" + rel)
        os.makedirs(os.path.dirname(dst) or root, exist_ok=True)
        with open(dst + ".part", "wb") as fh:
            fh.write(data)
        os.replace(dst + ".part", dst)
        return rel

    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(job, f, rel): f for f, rel in todo}
        for fut in as_completed(futs):
            f = futs[fut]
            done += 1
            try:
                rel = fut.result()
                with lock:
                    state[f.id] = {"rel": rel, "modified": f.modified}
                    moved[f.id] = "local:" + rel
            except Exception as e:  # noqa: BLE001
                errors.append(f"{f.name}: {e}")
            rate = done / max(time.time() - t0, 1e-3)
            bad = f" · ไม่สำเร็จ {len(errors)}" if errors else ""
            progress(done=done, message=f"⬇️ นำเข้า {done}/{len(todo)} · {rate:.1f} รูป/วินาที{bad}")
            if done % 100 == 0:
                save_state()              # closing the app half-way must not lose the progress
    save_state()
    return {"remote": len(files), "imported": len(todo) - len(errors), "skipped": skipped,
            "errors": errors, "moved": moved}


def migrate_cache(cache: "PhotoCache", root: str) -> dict:
    """v1.0 kept Drive photos in data/photos under opaque names. Copy them once into the
    readable local master folder (dept folder / person name) so nothing is downloaded again."""
    moved = {}
    for it in cache.items():
        src = it["local"]
        name = it.get("name") or os.path.basename(src)
        if not name.lower().endswith(IMAGE_EXT):
            name += os.path.splitext(src)[1] or ".jpg"
        rel = "/".join([safe_name(p) for p in it.get("path", [])] + [safe_name(name)])
        dst = local_path(root, "local:" + rel)
        if not os.path.exists(dst):
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with open(src, "rb") as a, open(dst, "wb") as b:
                b.write(a.read())
        moved[it["id"]] = "local:" + rel
    return moved


PHOTO_README = """Face PWK intelligent - โฟลเดอร์รูปต้นฉบับใบหน้าครูและบุคลากร
================================================================
ระบบอ่านรูปจากโฟลเดอร์นี้โดยตรง (ไม่ต้องดาวน์โหลดจาก Google Drive ทุกครั้ง)

วิธีตั้งชื่อ
  - 1 โฟลเดอร์ย่อย = 1 กลุ่มสาระ/ฝ่าย   เช่น  03คณิต\
  - ชื่อไฟล์ = ชื่อ-สกุล (มีรหัสนำหน้าได้)  เช่น  0301นางสาวใจดี  มีสุข.jpg
  - คนเดียวกันหลายรูป ให้เติม (2) (3) ท้ายชื่อ  เช่น  0301นางสาวใจดี  มีสุข (2).jpg
    (ยิ่งมีหลายมุม/หลายแสง ระบบยิ่งแม่น)

เพิ่ม/แก้/ลบรูปแล้ว กด "🔄 สแกนโฟลเดอร์" ในหน้าตั้งค่า หรือรอระบบสแกนอัตโนมัติ
ระบบจะวิเคราะห์เฉพาะรูปที่เปลี่ยน รูปเดิมไม่ต้องคำนวณใหม่
"""


def ensure_photo_dir(root: str):
    os.makedirs(root, exist_ok=True)
    rd = os.path.join(root, "อ่านก่อน README.txt")
    if not os.path.exists(rd):
        try:
            with open(rd, "w", encoding="utf-8-sig") as fh:
                fh.write(PHOTO_README)
        except OSError:
            pass


def has_photos(root: str) -> bool:
    for _, dirs, files in os.walk(root):
        if any(f.lower().endswith(IMAGE_EXT) for f in files):
            return True
    return False


# --------------------------------------------------------------------------- sync
class PhotoCache:
    """Local mirror of the Drive photos, keyed by Drive file id."""

    def __init__(self, root: str):
        self.root = root
        os.makedirs(root, exist_ok=True)
        self.manifest_path = os.path.join(root, "manifest.json")
        self.lock = threading.Lock()
        self.manifest: dict = {}
        if os.path.exists(self.manifest_path):
            try:
                with open(self.manifest_path, encoding="utf-8") as fh:
                    self.manifest = json.load(fh)
            except Exception:
                self.manifest = {}

    def save(self):
        with self.lock:
            tmp = self.manifest_path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(self.manifest, fh, ensure_ascii=False, indent=1)
            os.replace(tmp, self.manifest_path)

    def local_path(self, fid: str, ext: str = ".jpg") -> str:
        safe = re.sub(r"[^A-Za-z0-9_-]", "_", fid)[-80:]
        return os.path.join(self.root, safe + ext)

    def sync(self, source, progress, workers: int = 8) -> dict:
        progress(phase="list", message="📂 กำลังอ่านรายชื่อไฟล์จาก Google Drive ...")
        files = [f for f in source.list_files()
                 if f.name.lower().endswith(IMAGE_EXT) or f.mime.startswith("image/")
                 or "." not in f.name[-6:]]
        remote_ids = {f.id for f in files}
        todo = [f for f in files if self.manifest.get(f.id, {}).get("key") != f.key()
                or not os.path.exists(self.manifest.get(f.id, {}).get("local", ""))]
        removed = [fid for fid in list(self.manifest) if fid not in remote_ids]
        for fid in removed:
            p = self.manifest.pop(fid, {}).get("local")
            if p and os.path.exists(p):
                os.remove(p)
        # refresh metadata (paths may have been renamed) for unchanged files
        for f in files:
            if f.id in self.manifest:
                self.manifest[f.id].update({"name": f.name, "path": f.path})
        progress(phase="download", total=len(todo), done=0,
                 message=f"⬇️ พบ {len(files)} รูป · ต้องดาวน์โหลดใหม่ {len(todo)} รูป")
        errors = []
        done = 0
        t0 = time.time()

        def job(f: RemoteFile):
            data = source.fetch(f)
            ext = ".png" if data[:4] == b"\x89PNG" else ".jpg"
            p = self.local_path(f.id, ext)
            with open(p, "wb") as fh:
                fh.write(data)
            return f, p

        with ThreadPoolExecutor(max_workers=workers) as ex:
            futs = {ex.submit(job, f): f for f in todo}
            for fut in as_completed(futs):
                f = futs[fut]
                done += 1
                try:
                    _, p = fut.result()
                    with self.lock:
                        self.manifest[f.id] = {"name": f.name, "path": f.path, "key": f.key(),
                                               "local": p, "modified": f.modified}
                except Exception as e:  # noqa: BLE001
                    errors.append(f"{f.name}: {e}")
                rate = done / max(time.time() - t0, 1e-3)
                progress(done=done, message=f"⬇️ ดาวน์โหลด {done}/{len(todo)} · {rate:.1f} รูป/วินาที")
                if done % 20 == 0:
                    self.save()
        self.save()
        return {"total": len(files), "downloaded": len(todo) - len(errors),
                "removed": len(removed), "errors": errors}

    def items(self):
        return [dict(id=k, **v) for k, v in self.manifest.items() if os.path.exists(v.get("local", ""))]


def as_dict(f: RemoteFile) -> dict:
    return asdict(f)
