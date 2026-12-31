"""Sends entry logs to the Google Sheet through the Apps Script Web App (with retry outbox)."""
from __future__ import annotations

import json
import threading
import time
from datetime import datetime

import requests


class SheetLogger:
    def __init__(self, cfg, db):
        self.cfg, self.db = cfg, db
        self.last_error = None
        self.last_ok = None
        self._wake = threading.Event()
        threading.Thread(target=self._loop, daemon=True, name="sheet-outbox").start()

    @property
    def enabled(self) -> bool:
        return bool(self.cfg.get("sheet_logging") and self.cfg.get("apps_script_url"))

    def log_entry(self, ev: dict):
        if not self.cfg.get("sheet_logging"):
            return
        dt = datetime.fromtimestamp(ev["ts"])
        self.db.outbox_add({
            "event_id": ev["id"], "date": dt.strftime("%Y-%m-%d"), "time": dt.strftime("%H:%M:%S"),
            "name": ev.get("name"), "dept": ev.get("dept"), "code": ev.get("code") or "",
            "count_today": ev.get("count_today"), "count_total": ev.get("count_total"),
            "score": ev.get("score"), "room": self.cfg.get("room_name"),
            "manual": bool(ev.get("manual")), "emotion": ev.get("emotion") or "",
        })
        self._wake.set()

    def push_roster(self, persons: dict):
        if not self.enabled:
            return False
        rows = [{"code": p.get("code"), "name": p.get("name"), "dept": p.get("dept"),
                 "photos": p.get("photos"), "faces": p.get("faces")} for p in persons.values()]
        return self._post({"action": "roster", "persons": rows})

    def _post(self, body: dict):
        body["token"] = self.cfg.get("apps_script_token", "")
        r = requests.post(self.cfg["apps_script_url"], data=json.dumps(body, ensure_ascii=False).encode(),
                          headers={"Content-Type": "text/plain;charset=utf-8"}, timeout=60)
        r.raise_for_status()
        data = r.json()
        if not data.get("ok"):
            raise RuntimeError(data.get("error") or "sheet error")
        return data

    def test(self) -> dict:
        return self._post({"action": "ping"})

    def flush(self):
        rows = self.db.outbox_pending()
        if not rows:
            return 0
        ids = [r["id"] for r in rows]
        try:
            self._post({"action": "log", "events": [json.loads(r["payload"]) for r in rows]})
            self.db.outbox_mark(ids, True)
            self.last_ok, self.last_error = time.time(), None
            return len(ids)
        except Exception as e:  # noqa: BLE001
            self.db.outbox_mark(ids, False, str(e)[:300])
            self.last_error = str(e)
            return -1

    def _loop(self):
        delay = 5
        while True:
            self._wake.wait(timeout=delay)
            self._wake.clear()
            if not self.enabled:
                delay = 15
                continue
            n = self.flush()
            delay = 60 if n == -1 else 5

    def status(self):
        s = self.db.outbox_stats()
        s.update(enabled=self.enabled, last_error=self.last_error, last_ok=self.last_ok)
        return s
