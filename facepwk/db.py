"""SQLite storage for entry events, unknown faces and the Google Sheet outbox."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from datetime import datetime, timedelta

SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts REAL NOT NULL,
  day TEXT NOT NULL,
  pid TEXT NOT NULL,
  name TEXT, dept TEXT,
  score REAL,
  snapshot TEXT,
  camera TEXT,
  count_today INTEGER,
  count_total INTEGER,
  manual INTEGER DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ix_events_day ON events(day);
CREATE INDEX IF NOT EXISTS ix_events_pid ON events(pid);
CREATE TABLE IF NOT EXISTS unknowns (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts REAL NOT NULL, day TEXT NOT NULL,
  snapshot TEXT, best_pid TEXT, best_score REAL
);
CREATE INDEX IF NOT EXISTS ix_unknowns_day ON unknowns(day);
CREATE TABLE IF NOT EXISTS outbox (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts REAL NOT NULL, payload TEXT NOT NULL,
  tries INTEGER DEFAULT 0, last_error TEXT, sent INTEGER DEFAULT 0
);
"""


def day_of(ts: float) -> str:
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d")


class DB:
    def __init__(self, path: str):
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.lock = threading.Lock()
        with self.lock:
            self.conn.executescript(SCHEMA)
            self.conn.execute("PRAGMA journal_mode=WAL")
            cols = {r[1] for r in self.conn.execute("PRAGMA table_info(events)")}
            if "emotion" not in cols:     # added in v1.1 (mood at entry)
                self.conn.execute("ALTER TABLE events ADD COLUMN emotion TEXT")
                self.conn.execute("ALTER TABLE events ADD COLUMN happy INTEGER")
            self.conn.commit()

    def q(self, sql, args=()):
        with self.lock:
            return [dict(r) for r in self.conn.execute(sql, args).fetchall()]

    def x(self, sql, args=()):
        with self.lock:
            cur = self.conn.execute(sql, args)
            self.conn.commit()
            return cur.lastrowid

    # ------------------------------------------------------------------ events
    def add_event(self, pid, name, dept, score, snapshot, camera="", manual=False, ts=None,
                  emotion="", happy=None) -> dict:
        ts = ts or time.time()
        day = day_of(ts)
        ct = self.q("SELECT COUNT(*) c FROM events WHERE pid=? AND day=?", (pid, day))[0]["c"] + 1
        tt = self.q("SELECT COUNT(*) c FROM events WHERE pid=?", (pid,))[0]["c"] + 1
        first_of_day = self.q("SELECT COUNT(*) c FROM events WHERE day=?", (day,))[0]["c"] == 0
        eid = self.x("INSERT INTO events(ts,day,pid,name,dept,score,snapshot,camera,count_today,count_total,manual,"
                     "emotion,happy) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                     (ts, day, pid, name, dept, score, snapshot, camera, ct, tt, int(manual), emotion or "", happy))
        return {"id": eid, "ts": ts, "day": day, "pid": pid, "name": name, "dept": dept,
                "score": score, "snapshot": snapshot, "count_today": ct, "count_total": tt,
                "first_of_day": first_of_day, "manual": manual, "emotion": emotion or "", "happy": happy}

    def delete_event(self, eid: int):
        self.x("DELETE FROM events WHERE id=?", (eid,))

    def last_event(self, pid):
        r = self.q("SELECT * FROM events WHERE pid=? ORDER BY ts DESC LIMIT 1", (pid,))
        return r[0] if r else None

    def events(self, day=None, pid=None, limit=500, since=None, until=None):
        sql, args = "SELECT * FROM events WHERE 1=1", []
        if day:
            sql += " AND day=?"; args.append(day)
        if pid:
            sql += " AND pid=?"; args.append(pid)
        if since:
            sql += " AND day>=?"; args.append(since)
        if until:
            sql += " AND day<=?"; args.append(until)
        sql += " ORDER BY ts DESC LIMIT ?"; args.append(limit)
        return self.q(sql, args)

    def add_unknown(self, snapshot, best_pid, best_score, ts=None):
        ts = ts or time.time()
        return self.x("INSERT INTO unknowns(ts,day,snapshot,best_pid,best_score) VALUES(?,?,?,?,?)",
                      (ts, day_of(ts), snapshot, best_pid, best_score))

    def unknowns(self, day=None, limit=200):
        if day:
            return self.q("SELECT * FROM unknowns WHERE day=? ORDER BY ts DESC LIMIT ?", (day, limit))
        return self.q("SELECT * FROM unknowns ORDER BY ts DESC LIMIT ?", (limit,))

    # ------------------------------------------------------------------ stats
    def counts_by_person(self, day=None, since=None, until=None):
        sql, args = "SELECT pid, name, dept, COUNT(*) n, MIN(ts) first, MAX(ts) last FROM events WHERE 1=1", []
        if day:
            sql += " AND day=?"; args.append(day)
        if since:
            sql += " AND day>=?"; args.append(since)
        if until:
            sql += " AND day<=?"; args.append(until)
        sql += " GROUP BY pid ORDER BY n DESC, last DESC"
        return self.q(sql, args)

    def dashboard(self, day: str) -> dict:
        d = datetime.strptime(day, "%Y-%m-%d")
        today = self.q("SELECT COUNT(*) n, COUNT(DISTINCT pid) u FROM events WHERE day=?", (day,))[0]
        hourly = [0] * 24
        for r in self.q("SELECT ts FROM events WHERE day=?", (day,)):
            hourly[datetime.fromtimestamp(r["ts"]).hour] += 1
        week = []
        for i in range(6, -1, -1):
            dd = (d - timedelta(days=i)).strftime("%Y-%m-%d")
            r = self.q("SELECT COUNT(*) n, COUNT(DISTINCT pid) u FROM events WHERE day=?", (dd,))[0]
            week.append({"day": dd, "n": r["n"], "u": r["u"]})
        depts = self.q("SELECT dept, COUNT(*) n FROM events WHERE day=? GROUP BY dept ORDER BY n DESC", (day,))
        month = d.strftime("%Y-%m")
        mtop = self.q("SELECT pid, name, dept, COUNT(*) n FROM events WHERE substr(day,1,7)=? "
                      "GROUP BY pid ORDER BY n DESC LIMIT 10", (month,))
        unk = self.q("SELECT COUNT(*) n FROM unknowns WHERE day=?", (day,))[0]["n"]
        total = self.q("SELECT COUNT(*) n FROM events")[0]["n"]
        first = self.q("SELECT * FROM events WHERE day=? ORDER BY ts ASC LIMIT 1", (day,))
        peak = max(range(24), key=lambda h: hourly[h]) if any(hourly) else None
        moods = self.q("SELECT emotion, COUNT(*) n FROM events WHERE day=? AND emotion<>'' "
                       "GROUP BY emotion ORDER BY n DESC", (day,))
        hp = self.q("SELECT AVG(happy) a FROM events WHERE day=? AND happy IS NOT NULL", (day,))[0]["a"]
        return {"day": day, "entries": today["n"], "unique": today["u"], "hourly": hourly,
                "week": week, "depts": depts, "month_top": mtop, "unknowns": unk,
                "all_time": total, "first": first[0] if first else None, "peak_hour": peak,
                "people_today": self.counts_by_person(day=day),
                "moods": moods, "happy_avg": round(hp) if hp is not None else None}

    # ------------------------------------------------------------------ outbox
    def outbox_add(self, payload: dict):
        self.x("INSERT INTO outbox(ts,payload) VALUES(?,?)", (time.time(), json.dumps(payload, ensure_ascii=False)))

    def outbox_pending(self, limit=50, max_tries=8):
        return self.q("SELECT * FROM outbox WHERE sent=0 AND tries<? ORDER BY id LIMIT ?", (max_tries, limit))

    def outbox_mark(self, ids, ok, err=None):
        with self.lock:
            for i in ids:
                if ok:
                    self.conn.execute("UPDATE outbox SET sent=1 WHERE id=?", (i,))
                else:
                    self.conn.execute("UPDATE outbox SET tries=tries+1, last_error=? WHERE id=?", (err, i))
            self.conn.commit()

    def outbox_stats(self):
        r = self.q("SELECT SUM(sent=0 AND tries<8) pending, SUM(sent=1) sent, SUM(sent=0 AND tries>=8) failed FROM outbox")[0]
        return {k: int(v or 0) for k, v in r.items()}
