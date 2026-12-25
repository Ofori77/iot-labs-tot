"""Energy accounting. Gross avoided = P_lamp * (monitored - lamp_on) vs an always-on
baseline. Net subtracts system overhead. Data gaps are excluded from 'monitored'."""
import time
from datetime import date

import config as cfg
from util import today


class EnergyTracker:
    FLUSH_S = 30

    def __init__(self, db, lamp_w=cfg.LAMP_POWER_W, overhead_w=cfg.SYSTEM_OVERHEAD_W):
        self.db, self.lamp_w, self.overhead_w = db, lamp_w, overhead_w
        self._last = None
        self._pending_m = self._pending_on = 0.0
        self._last_flush = time.monotonic()
        self._base = db.energy_totals(today())

    def tick(self, now, lamp_on):
        if self._last is not None:
            dt = now - self._last
            if dt <= cfg.MONITOR_GAP_S:          # longer = data gap, excluded
                self._pending_m += dt
                self._pending_on += dt if lamp_on else 0.0
        self._last = now
        if now - self._last_flush >= self.FLUSH_S:
            self.flush()
            self._last_flush = now

    def flush(self):
        self.db.add_energy(today(), self._pending_m, self._pending_on)
        self._pending_m = self._pending_on = 0.0
        self._base = self.db.energy_totals(today())

    def _kwh(self, monitored_s, on_s):
        gross = self.lamp_w * (monitored_s - on_s) / 3.6e6
        return gross, gross - self.overhead_w * monitored_s / 3.6e6

    def config(self) -> dict:
        return {"lampPowerW": self.lamp_w, "systemOverheadW": self.overhead_w}

    def summary(self) -> dict:
        t_m, t_on, a_m, a_on = self._base
        t_m, t_on = t_m + self._pending_m, t_on + self._pending_on
        a_m, a_on = a_m + self._pending_m, a_on + self._pending_on
        (t_g, t_n), (a_g, a_n) = self._kwh(t_m, t_on), self._kwh(a_m, a_on)
        return {"todayKWh": round(t_g, 6), "totalKWh": round(a_g, 6),
                "netTodayKWh": round(t_n, 6), "netTotalKWh": round(a_n, 6),
                "assumptions": {**self.config(), "baseline": "lamp always on while monitored",
                                "gapsExcluded": True}}

    def _entry(self, key, label, monitored, on):
        gross, net = self._kwh(monitored, on)
        return {key: label, "monitoredS": round(monitored), "lampOnS": round(on),
                "grossKWh": round(gross, 6), "netKWh": round(net, 6)}

    def days(self):
        return [self._entry("day", d, m, on) for d, m, on in self.db.energy_days()]

    def weeks(self):
        agg = {}
        for d, m, on in self.db.energy_days():
            y, w, _ = date.fromisoformat(d).isocalendar()
            a = agg.setdefault(f"{y}-W{w:02d}", [0.0, 0.0])
            a[0] += m
            a[1] += on
        return [self._entry("week", k, m, on) for k, (m, on) in agg.items()]
