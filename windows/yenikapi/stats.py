"""Kullanım veritabanı (SQLite): 10 dakikalık uygulama kovaları + günlük uç noktalar."""
from __future__ import annotations

import sqlite3
import threading
import time
from datetime import datetime, timedelta

from .paths import data_dir

BUCKET = 600  # sn
PERIODS = ["live", "hour", "day", "week", "month"]
TITLES = {"live": "Anlık", "hour": "Saatlik", "day": "Günlük", "week": "Haftalık", "month": "Aylık"}
MONTHS = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"]


class Stats:
    def __init__(self, path=None):
        self.db = sqlite3.connect(str(path or data_dir() / "stats.db"), check_same_thread=False, timeout=10)
        self.lock = threading.Lock()
        with self.lock, self.db:
            self.db.execute("PRAGMA journal_mode=WAL")
            self.db.execute("CREATE TABLE IF NOT EXISTS app_bucket(b INTEGER, app TEXT, path TEXT, rx INTEGER, tx INTEGER, PRIMARY KEY(b, app))")
            self.db.execute("CREATE TABLE IF NOT EXISTS endpoint(day INTEGER, app TEXT, ip TEXT, port INTEGER, proto INTEGER, host TEXT,"
                            " rx INTEGER, tx INTEGER, conns INTEGER, first REAL, last REAL, PRIMARY KEY(day, app, ip, port, proto))")
            self.db.execute("CREATE INDEX IF NOT EXISTS ep_last ON endpoint(last)")

    def add_usage(self, rows):
        """rows: (ts, app, path, rx, tx)"""
        with self.lock, self.db:
            self.db.executemany(
                "INSERT INTO app_bucket VALUES(?,?,?,?,?) ON CONFLICT(b, app) DO UPDATE SET rx=rx+excluded.rx, tx=tx+excluded.tx, path=excluded.path",
                [(int(ts // BUCKET), a, p, rx, tx) for ts, a, p, rx, tx in rows])

    def add_endpoints(self, rows):
        """rows: (ts, app, ip, port, proto, host, rx, tx, new_conn)"""
        with self.lock, self.db:
            self.db.executemany(
                "INSERT INTO endpoint VALUES(?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(day, app, ip, port, proto) DO UPDATE SET "
                "rx=rx+excluded.rx, tx=tx+excluded.tx, conns=conns+excluded.conns, last=excluded.last, host=COALESCE(excluded.host, host)",
                [(int(ts // 86400), a, ip, port, pr, h, rx, tx, n, ts, ts) for ts, a, ip, port, pr, h, rx, tx, n in rows])

    @staticmethod
    def range(period: str, now: float | None = None) -> tuple[float, float]:
        now = now or time.time()
        d = datetime.fromtimestamp(now)
        start = {
            "live": now - 3600, "hour": now - 3600,
            "day": d.replace(hour=0, minute=0, second=0, microsecond=0).timestamp(),
            "week": (d - timedelta(days=d.weekday())).replace(hour=0, minute=0, second=0, microsecond=0).timestamp(),
            "month": d.replace(day=1, hour=0, minute=0, second=0, microsecond=0).timestamp(),
        }[period]
        return start, now

    def summary(self, start: float, end: float) -> list[tuple[str, str, int, int]]:
        with self.lock:
            return self.db.execute("SELECT app, MAX(path), SUM(rx), SUM(tx) FROM app_bucket WHERE b>=? AND b<=? GROUP BY app "
                                   "ORDER BY SUM(rx)+SUM(tx) DESC", (int(start // BUCKET), int(end // BUCKET))).fetchall()

    @staticmethod
    def bins(period: str, now: float | None = None) -> list[tuple[float, str]]:
        now = now or time.time()
        d = datetime.fromtimestamp(now)
        if period in ("live", "hour"):
            h0 = d.replace(minute=0, second=0, microsecond=0)
            return [((h0 - timedelta(hours=i)).timestamp(), f"{(h0 - timedelta(hours=i)).hour:02d}") for i in range(23, -1, -1)]
        if period == "day":
            d0 = d.replace(hour=0, minute=0, second=0, microsecond=0)
            return [((d0 - timedelta(days=i)).timestamp(), str((d0 - timedelta(days=i)).day)) for i in range(13, -1, -1)]
        if period == "week":
            w0 = (d - timedelta(days=d.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
            return [((w0 - timedelta(weeks=i)).timestamp(), f"{(w0 - timedelta(weeks=i)).day}/{(w0 - timedelta(weeks=i)).month}") for i in range(7, -1, -1)]
        m0 = d.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        out = []
        for i in range(5, -1, -1):
            y, m = m0.year, m0.month - i
            while m <= 0:
                m += 12
                y -= 1
            out.append((datetime(y, m, 1).timestamp(), MONTHS[m - 1]))
        return out

    def timeline(self, period: str, app: str | None, now: float | None = None) -> list[tuple[str, int, int]]:
        now = now or time.time()
        bins = self.bins(period, now)
        edges = [b for b, _ in bins] + [now + 1]
        q = "SELECT b, SUM(rx), SUM(tx) FROM app_bucket WHERE b>=? " + ("AND app=? " if app else "") + "GROUP BY b"
        args = (int(edges[0] // BUCKET),) + ((app,) if app else ())
        with self.lock:
            rows = self.db.execute(q, args).fetchall()
        rx = [0] * len(bins)
        tx = [0] * len(bins)
        for b, r, t in rows:
            ts = b * BUCKET
            for i in range(len(bins)):
                if edges[i] <= ts < edges[i + 1]:
                    rx[i] += r
                    tx[i] += t
                    break
        return [(bins[i][1], rx[i], tx[i]) for i in range(len(bins))]

    def endpoints(self, app: str, since: float):
        with self.lock:
            return self.db.execute("SELECT host, ip, port, proto, SUM(rx), SUM(tx), SUM(conns), MAX(last) FROM endpoint "
                                   "WHERE app=? AND last>=? GROUP BY ip, port, proto ORDER BY SUM(rx)+SUM(tx) DESC LIMIT 500",
                                   (app, since)).fetchall()

    def recent(self, since: float):
        with self.lock:
            return self.db.execute("SELECT app, host, ip, port, proto, rx, tx, last FROM endpoint WHERE last>=? "
                                   "ORDER BY last DESC LIMIT 1000", (since,)).fetchall()

    def path_of(self, app: str) -> str:
        with self.lock:
            r = self.db.execute("SELECT path FROM app_bucket WHERE app=? AND path!='' ORDER BY b DESC LIMIT 1", (app,)).fetchone()
        return r[0] if r else ""

    def purge(self):
        now = time.time()
        with self.lock, self.db:
            self.db.execute("DELETE FROM app_bucket WHERE b < ?", (int((now - 400 * 86400) // BUCKET),))
            self.db.execute("DELETE FROM endpoint WHERE last < ?", (now - 31 * 86400,))

    def clear(self):
        with self.lock, self.db:
            self.db.execute("DELETE FROM app_bucket")
            self.db.execute("DELETE FROM endpoint")
