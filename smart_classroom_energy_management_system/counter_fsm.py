"""Crossing finite-state machine (pure logic, no hardware, so it is unit-testable).

Zones: D = doorway (IR-L or IR-R), U = inner zone (US-1 or US-2).
Entry = D then U.  Exit = U then D.  A crossing is committed ONCE, after both
zones clear in the correct order.

States: IDLE -> ARMED (first zone seen) -> SEEN (second zone seen) -> REARM -> IDLE
"""
from dataclasses import dataclass

import config as cfg

IDLE, ARMED, SEEN, REARM = "IDLE", "ARMED", "SEEN", "REARM"
ENTRY, EXIT, UNCERTAIN, CANCEL = "ENTRY", "EXIT", "UNCERTAIN", "CANCEL"


@dataclass
class CrossingEvent:
    kind: str
    detail: str = ""


class CrossingFSM:
    def __init__(self, transit_window_s=cfg.TRANSIT_WINDOW_S,
                 clear_timeout_s=cfg.CLEAR_TIMEOUT_S,
                 rearm_clear_s=cfg.REARM_CLEAR_S, blockage_s=cfg.BLOCKAGE_S):
        self.transit_window_s = transit_window_s
        self.clear_timeout_s = clear_timeout_s
        self.rearm_clear_s = rearm_clear_s
        self.blockage_s = blockage_s
        self.state = IDLE
        self.first = self.second = None
        self.t_start = self.t_seen = 0.0
        self.first_cleared = None
        self._active_since = self._clear_since = None
        self._blocked = False

    @property
    def busy(self) -> bool:
        """True while a crossing candidate is in progress."""
        return self.state in (ARMED, SEEN)

    def update(self, now: float, d: bool, u: bool) -> list:
        """Feed the current zone levels; returns a list of CrossingEvent."""
        zones = {"D": d, "U": u}
        handler = {IDLE: self._idle, ARMED: self._armed,
                   SEEN: self._seen, REARM: self._rearm}[self.state]
        return handler(now, zones)

    # -- state handlers ------------------------------------------------------
    def _idle(self, now, z):
        if not (z["D"] or z["U"]):
            return []
        if z["D"] and z["U"]:
            return self._finish(now, UNCERTAIN, "both zones active at once")
        self.first = "D" if z["D"] else "U"
        self.second = "U" if self.first == "D" else "D"
        self.t_start = now
        self.state = ARMED
        return []

    def _armed(self, now, z):
        if z[self.second]:
            self.state = SEEN
            self.t_seen = now
            self.first_cleared = None if z[self.first] else "first"  # clear gap allowed
            return []
        if now - self.t_start > self.transit_window_s:
            return self._finish(now, CANCEL, f"{self.first} only: no {self.second} within {self.transit_window_s:g} s")
        return []

    def _seen(self, now, z):
        f, s = z[self.first], z[self.second]
        if self.first_cleared is None:           # remember which zone cleared first
            if not f and not s:
                self.first_cleared = "both"
            elif not f:
                self.first_cleared = "first"
            elif not s:
                self.first_cleared = "second"
        if not f and not s:
            if self.first_cleared in ("first", "both"):
                direction = ENTRY if self.first == "D" else EXIT
                return self._finish(now, direction, f"{self.first}->{self.second} in {self.t_seen - self.t_start:.2f} s")
            return self._finish(now, UNCERTAIN, "contradictory clearance order")
        if now - self.t_seen > self.clear_timeout_s:
            return self._finish(now, UNCERTAIN, "unresolved timeout")
        return []

    def _rearm(self, now, z):
        if z["D"] or z["U"]:
            self._clear_since = None
            if self._active_since is None:
                self._active_since = now
            if not self._blocked and now - self._active_since > self.blockage_s:
                self._blocked = True
                return [CrossingEvent(UNCERTAIN, "blockage")]
            return []
        self._active_since = None
        if self._clear_since is None:
            self._clear_since = now
        if now - self._clear_since >= self.rearm_clear_s:
            self.state = IDLE
            self._blocked = False
        return []

    def _finish(self, now, kind, detail):
        self.state = REARM
        self._active_since, self._clear_since = now, None
        return [CrossingEvent(kind, detail)]
