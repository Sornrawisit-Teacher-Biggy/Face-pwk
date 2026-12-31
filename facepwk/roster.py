"""Roster: who each face belongs to (student class / teacher subject group and position).

The face photos only carry a name (file name) and a folder. The school's own lists add the rest:
  * students : student id, name, class (ม.1/2) and number, e.g. the "student" sheet of
               "รายชื่อครูปวค 2_2569.xlsx" or the StudentCare export (ระดับชั้น / ห้อง / ลำดับ)
  * staff    : name, position (วิทยฐานะ) and the subject group taken from the group heading rows
               ("กลุ่มสาระการเรียนรู้คณิตศาสตร์", "กลุ่มผู้บริหาร", ...)

Only these columns are kept. Birthdays, citizen id numbers and phone numbers are never read.
The roster is stored on this computer only (data/roster.json).
"""
from __future__ import annotations

import csv
import difflib
import io
import json
import os
import re
import threading
import time

import requests

UA = {"User-Agent": "Mozilla/5.0 FacePWK/1.4"}

# titles in front of Thai names (longest first so "นางสาว" wins over "นาง")
_TITLES = ["ว่าที่ร้อยตรีหญิง", "ว่าที่ร้อยตรี", "ว่าที่ ร.ต.หญิง", "ว่าที่ ร.ต.", "ว่าที่ร.ต.", "เด็กชาย", "เด็กหญิง",
           "นางสาว", "ด.ช.", "ด.ญ.", "น.ส.", "ดร.", "นาย", "นาง", "Mr.", "Mrs.", "Ms.", "Miss"]
_TITLE_RE = re.compile(r"^\s*(?:" + "|".join(re.escape(t) for t in _TITLES) + r")\s*")
_STUDENT_TITLE = re.compile(r"^\s*(ด\.ช\.|ด\.ญ\.|เด็กชาย|เด็กหญิง)")


def clean(s) -> str:
    """Whitespace incl. no-break spaces collapsed; None -> ''."""
    if s is None:
        return ""
    if isinstance(s, float) and s.is_integer():
        s = int(s)
    return re.sub(r"\s+", " ", str(s).replace("\xa0", " ").replace("\u200b", "")).strip()


def strip_title(name: str) -> str:
    name = clean(name)
    for _ in range(2):                       # "ว่าที่ร้อยตรี ดร." etc.
        name = _TITLE_RE.sub("", name)
    return name.strip()


def name_key(name: str) -> str:
    """Key used to join a photo with a roster row: no title, no spaces, common typos folded."""
    k = re.sub(r"\s+", "", strip_title(name))
    k = k.replace("เเ", "แ").replace("ํา", "ำ")     # double sara e / nikhahit+aa typed instead of แ / ำ
    return k


def first_name(name: str) -> str:
    return (strip_title(name).split(" ") or [""])[0]


def norm_class(s: str) -> str:
    """'ม.1/2', 'ม.1-2', 'ม1/2', 'ม. 1 / 2' -> 'ม.1/2'; 'ม.1' -> 'ม.1'."""
    s = clean(s)
    m = re.search(r"ม\.?\s*(\d)\s*(?:[/\-_.]\s*(\d{1,2}))?", s)
    if not m:
        return s
    return f"ม.{m.group(1)}" + (f"/{int(m.group(2))}" if m.group(2) else "")


_CLASS_FOLDER = re.compile(r"^\s*ม\.?\s*\d\s*(?:[/\-_.]\s*\d{1,2})?\s*$")


def class_from_folders(folders: list) -> str:
    """Deepest folder that looks like a class: ['นักเรียน','ม.1','ม.1-2'] -> 'ม.1/2'."""
    best = ""
    for f in folders or []:
        if _CLASS_FOLDER.match(clean(f)):
            c = norm_class(f)
            if len(c) >= len(best):
                best = c
    return best


def short_group(g: str) -> str:
    g = clean(g)
    return re.sub(r"^กล[ุ]?่มสาระการเรียนรู้\s*", "กลุ่มสาระฯ ", g)


# --------------------------------------------------------------------------- parsing
def _find(header: list[str], *words) -> int:
    for i, h in enumerate(header):
        if any(w in h for w in words):
            return i
    return -1


def parse_rows(rows: list[list], sheet_name: str = "") -> list[dict]:
    """Turn one table (list of rows) into roster records. Detects student / staff tables."""
    rows = [[clean(c) for c in r] for r in rows]
    hi = next((i for i, r in enumerate(rows[:15]) if any("ชื่อ" in c for c in r)), -1)
    if hi < 0:
        return []
    header = rows[hi]
    c_name = _find(header, "ชื่อ-นามสกุล", "ชื่อ - นามสกุล", "ชื่อ-สกุล", "ชื่อ")
    c_room = _find(header, "ห้องเรียน")
    c_level = _find(header, "ระดับชั้น", "ชั้น")
    c_roomno = _find(header, "ห้อง") if c_room < 0 else -1
    c_sid = _find(header, "รหัสนักเรียน", "เลขประจำตัวนักเรียน", "รหัส")
    c_no = _find(header, "เลขที่", "ลำดับ", "ที่")
    c_pos = _find(header, "วิทยฐานะ", "ตำแหน่ง")
    c_group = _find(header, "กลุ่มสาระ", "กลุ่มงาน", "ฝ่าย")
    is_student = (c_room >= 0 or c_level >= 0) and c_pos < 0
    out, group = [], ""

    def cell(r, i):
        return r[i] if 0 <= i < len(r) else ""

    for r in rows[hi + 1:]:
        name = cell(r, c_name)
        if not name:
            continue
        if is_student:
            klass = norm_class(cell(r, c_room)) if c_room >= 0 else norm_class(
                f"{cell(r, c_level)}/{cell(r, c_roomno)}" if c_roomno >= 0 else cell(r, c_level))
            if not klass.startswith("ม."):
                continue
            out.append({"role": "student", "name": name, "class": klass,
                        "no": cell(r, c_no) if c_no not in (c_sid,) else "", "sid": cell(r, c_sid)})
        else:
            no, pos = cell(r, c_no), cell(r, c_pos)
            # a heading row ("กลุ่มสาระการเรียนรู้ภาษาไทย") has a name but no number and no position
            if not no and not pos and not any(cell(r, i) for i in range(len(r)) if i != c_name):
                group = name
                continue
            out.append({"role": "staff", "name": name, "position": pos,
                        "group": cell(r, c_group) or group, "no": no})
    return out


def parse_file(data: bytes, filename: str = "") -> list[dict]:
    """xlsx / csv bytes -> records from every sheet."""
    recs: list[dict] = []
    if data[:2] == b"PK":                             # xlsx (zip)
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        for ws in wb.worksheets:
            recs += parse_rows([list(r) for r in ws.iter_rows(values_only=True)], ws.title)
        return recs
    text = data.decode("utf-8-sig", errors="replace")
    return parse_rows(list(csv.reader(io.StringIO(text))), filename)


def sheet_id(url: str) -> str:
    m = re.search(r"/(?:spreadsheets/d|file/d)/([A-Za-z0-9_-]{20,})", url or "") or \
        re.search(r"[?&]id=([A-Za-z0-9_-]{20,})", url or "")
    return m.group(1) if m else ""


def download_sheet(url: str) -> bytes:
    """Google Sheet / Excel file on Drive shared as 'anyone with the link' -> xlsx bytes."""
    fid = sheet_id(url)
    if not fid:
        raise RuntimeError("ลิงก์ไม่ถูกต้อง: " + url)
    tries = [f"https://docs.google.com/spreadsheets/d/{fid}/export?format=xlsx",
             f"https://drive.usercontent.google.com/download?id={fid}&export=download&confirm=t"]
    last = ""
    for u in tries:
        try:
            r = requests.get(u, timeout=60, headers=UA)
            if r.status_code == 200 and r.content[:2] == b"PK":
                return r.content
            last = f"HTTP {r.status_code}"
        except requests.RequestException as e:
            last = str(e)
    raise RuntimeError("ดาวน์โหลดรายชื่อไม่ได้ - ตั้งค่าแชร์เป็น 'ทุกคนที่มีลิงก์ดูได้' "
                       f"หรือดาวน์โหลดไฟล์ Excel แล้วกด 📤 อัปโหลดไฟล์รายชื่อแทน ({last})")


# --------------------------------------------------------------------------- store
class Roster:
    def __init__(self, data_dir: str):
        self.path = os.path.join(data_dir, "roster.json")
        self.lock = threading.Lock()
        self.records: dict[str, dict] = {}      # name_key -> record
        self.sources: list[dict] = []
        self.updated = None
        self._keys: list[str] = []
        self._fuzzy: dict[str, str | None] = {}
        if os.path.exists(self.path):
            try:
                with open(self.path, encoding="utf-8") as fh:
                    d = json.load(fh)
                self.records, self.sources, self.updated = d.get("records", {}), d.get("sources", []), d.get("updated")
            except Exception as e:  # noqa: BLE001
                print("[roster] cannot read roster.json:", e)
        self._index()

    def _index(self):
        self._keys = [k for k in self.records if "#" not in k]
        self._fuzzy = {}

    def save(self):
        with self.lock:
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump({"records": self.records, "sources": self.sources, "updated": self.updated},
                          fh, ensure_ascii=False)
            os.replace(tmp, self.path)

    def merge(self, recs: list[dict], source: str) -> dict:
        """Add / update records. A later file wins for the same person."""
        n_st = n_sf = 0
        with self.lock:
            for r in recs:
                k = name_key(r["name"])
                if not k:
                    continue
                if r.get("class"):
                    # also keep "name#class" so two students with the same name stay apart
                    ck = f"{k}#{r['class']}"
                    self.records[ck] = {**self.records.get(ck, {}), **r}
                    prev = self.records.get(k)
                    if prev and prev.get("class") and prev.get("class") != r["class"]:
                        self.records[k] = {**prev, "ambiguous": True}
                        continue
                old = self.records.get(k, {})
                rec = {**old, **{a: b for a, b in r.items() if b not in ("", None)}}
                self.records[k] = rec
                if r["role"] == "student":
                    n_st += 1
                else:
                    n_sf += 1
            self.sources = [s for s in self.sources if s.get("source") != source] + [
                {"source": source, "students": n_st, "staff": n_sf, "ts": time.time()}]
            self.updated = time.time()
            self._index()
        self.save()
        return {"students": n_st, "staff": n_sf, "total": len(self.records)}

    def clear(self):
        with self.lock:
            self.records, self.sources, self.updated = {}, [], time.time()
            self._index()
        self.save()

    def lookup(self, name: str, klass: str = "") -> dict | None:
        k = name_key(name)
        if klass and f"{k}#{klass}" in self.records:
            return self.records[f"{k}#{klass}"]
        r = self.records.get(k)
        if r is not None and r.get("ambiguous"):
            return None                          # same name in two classes and no class to tell them apart
        if r is not None or not k:
            return r
        if k not in self._fuzzy:                 # small typos between the photo name and the list
            m = difflib.get_close_matches(k, self._keys, n=1, cutoff=0.9)
            self._fuzzy[k] = m[0] if m else None
        fk = self._fuzzy[k]
        return self.records.get(fk) if fk else None

    def classes(self) -> list[str]:
        cs = {r["class"] for r in self.records.values() if r.get("class")}  # aliases share classes
        return sorted(cs, key=_class_sort)

    def students_in(self, classes: list[str]) -> list[dict]:
        want = {norm_class(c) for c in classes if c}
        grades = {c for c in want if "/" not in c}
        out = []
        for k, r in self.records.items():
            c = r.get("class", "")
            if "#" not in k:
                continue                         # every student has exactly one "name#class" key
            if r.get("role") == "student" and (c in want or c.split("/")[0] in grades):
                out.append({**r, "key": k})
        out.sort(key=lambda r: (_class_sort(r["class"]), _int(r.get("no")), r["name"]))
        return out

    def stats(self) -> dict:
        st = sum(1 for k in self.records if "#" in k)
        sf = sum(1 for r in self.records.values() if r.get("role") == "staff")
        return {"students": st, "staff": sf, "classes": len(self.classes()),
                "sources": self.sources, "updated": self.updated}


def _int(v) -> int:
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return 9999


def _class_sort(c: str):
    m = re.match(r"ม\.(\d)(?:/(\d+))?", c or "")
    return (int(m.group(1)), int(m.group(2) or 0)) if m else (99, 0)


def describe(person: dict, rec: dict | None, folders: list | None = None) -> dict:
    """Fields shown under a face: student -> class + number, staff -> subject group + position."""
    name = person.get("name", "")
    klass = (rec or {}).get("class") or class_from_folders(folders or [])
    role = (rec or {}).get("role") or ("student" if (klass or _STUDENT_TITLE.match(name)) else "staff")
    out = {"role": role, "klass": "", "no": "", "sid": "", "group": "", "position": "", "subtitle": ""}
    if role == "student":
        no = (rec or {}).get("no", "")
        out.update(klass=klass, no=no, sid=(rec or {}).get("sid", ""))
        out["subtitle"] = f"🎒 นักเรียน {klass}" + (f" · เลขที่ {no}" if no else "") if klass else "🎒 นักเรียน"
    else:
        group = (rec or {}).get("group") or person.get("dept", "")
        pos = (rec or {}).get("position", "")
        out.update(group=group, position=pos)
        out["subtitle"] = " · ".join(x for x in (short_group(group), pos) if x) or "🧑‍🏫 บุคลากร"
    return out
