"""SQLite persistence: state history, events, daily energy accumulators."""
import sqlite3
import threading

from util import utc_now

SCHEMA = """
CREATE TABLE IF NOT EXISTS occupancy_history(
    time TEXT, count INTEGER, state TEXT, mode TEXT, lamp_on INTEGER);
CREATE TABLE IF NOT EXISTS events(time TEXT, kind TEXT, detail TEXT);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS energy_daily(
    day TEXT PRIMARY KEY, monitored_s REAL, on_s REAL);
"""


class Database:
    def __init__(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._lock = threading.Lock()
        with self._lock:
            self._conn.executescript(SCHEMA)

    def _run(self, sql, args=()):
        with self._lock:
            rows = self._conn.execute(sql, args).fetchall()
            self._conn.commit()
            return rows

    def log_state(self, count, state, mode, lamp_on):
        self._run("INSERT INTO occupancy_history VALUES(?,?,?,?,?)",
                  (utc_now(), count, state, mode, int(lamp_on)))

    def log_event(self, kind, detail=""):
        self._run("INSERT INTO events VALUES(?,?,?)", (utc_now(), kind, detail))

    def last_count(self) -> int:
        rows = self._run("SELECT count FROM occupancy_history ORDER BY rowid DESC LIMIT 1")
        return rows[0][0] if rows else 0

    def history(self, start=None, end=None, limit=20000):
        sql, args, where = "SELECT time,count,state,mode,lamp_on FROM occupancy_history", [], []
        if start:
            where.append("time >= ?"), args.append(start)
        if end:
            where.append("time <= ?"), args.append(end)
        if where:
            sql += " WHERE " + " AND ".join(where)
        rows = self._run(sql + " ORDER BY time LIMIT ?", (*args, limit))
        return [{"time": t, "count": c, "state": s, "mode": m, "on": bool(o)}
                for t, c, s, m, o in rows]

    def add_energy(self, day, monitored_s, on_s):
        self._run("""INSERT INTO energy_daily VALUES(?,?,?)
                     ON CONFLICT(day) DO UPDATE SET
                     monitored_s = monitored_s + excluded.monitored_s,
                     on_s = on_s + excluded.on_s""", (day, monitored_s, on_s))

    def energy_totals(self, day):
        """(today_monitored_s, today_on_s, total_monitored_s, total_on_s)"""
        today = self._run("SELECT monitored_s,on_s FROM energy_daily WHERE day=?", (day,))
        total = self._run("SELECT COALESCE(SUM(monitored_s),0), COALESCE(SUM(on_s),0) "
                          "FROM energy_daily")[0]
        t_m, t_on = today[0] if today else (0.0, 0.0)
        return t_m, t_on, total[0], total[1]

    def get_setting(self, key, default=None):
        rows = self._run("SELECT value FROM settings WHERE key=?", (key,))
        return rows[0][0] if rows else default

    def set_setting(self, key, value):
        self._run("INSERT INTO settings VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                  (key, str(value)))

    def events(self, start=None, end=None, limit=500):
        """Newest first."""
        sql, args, where = "SELECT time,kind,detail FROM events", [], []
        if start:
            where.append("time >= ?"), args.append(start)
        if end:
            where.append("time <= ?"), args.append(end)
        if where:
            sql += " WHERE " + " AND ".join(where)
        rows = self._run(sql + " ORDER BY time DESC, rowid DESC LIMIT ?", (*args, limit))
        return [{"time": t, "kind": k, "detail": d} for t, k, d in rows]

    def energy_days(self, limit=60):
        """[(day, monitored_s, on_s)] newest first."""
        return self._run("SELECT day,monitored_s,on_s FROM energy_daily ORDER BY day DESC LIMIT ?", (limit,))
