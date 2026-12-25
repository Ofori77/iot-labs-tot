"""RoomController: the ONE thread that owns counts, lighting and published state.

Everything that can change the count (sensor samples, manager commands) arrives
through a single ordered queue, so there are no race conditions."""
import logging
from collections import deque
import queue
import threading
import time
from concurrent.futures import Future

import config as cfg
from counter_fsm import ENTRY, EXIT, UNCERTAIN, CrossingFSM
from occupancy import TRUSTED, Occupancy
from util import utc_now

log = logging.getLogger(__name__)
MODE_SHORT = {"AUTO": "AUTO", "FORCE_ON": "F-ON", "FORCE_OFF": "F-OFF"}


class ControllerError(Exception):
    """A manager command was refused (maps to HTTP 409)."""


class RoomController:
    def __init__(self, db, hub, cmd_queue, display, lighting, energy):
        self.db, self.hub, self.queue = db, hub, cmd_queue
        self.display, self.lighting, self.energy = display, lighting, energy
        self.fsm = CrossingFSM()
        self.occ = Occupancy(db.last_count())
        self.occ.capacity = int(db.get_setting("capacity", cfg.CAPACITY))
        self.off_delay_s = int(db.get_setting("off_delay_s", cfg.OFF_DELAY_S))
        energy.lamp_w = float(db.get_setting("lamp_w", energy.lamp_w))
        energy.overhead_w = float(db.get_setting("overhead_w", energy.overhead_w))
        self._alerts, self._alert_seq = deque(maxlen=200), 0
        self._prev_trusted = self._prev_over = False
        self.d = self.u = False
        now = time.monotonic()
        self._last_boundary = self._last_step = now
        self._empty_since = None
        self._settle_until = now + cfg.PIR_SETTLE_S
        self._pir_seen = float("-inf")
        self._last_fp, self._last_snap_t, self._last_log_t = None, 0.0, now
        self._seq, self._latest = 0, (0, {})
        self._stop = threading.Event()
        self._thread = None

    # ---- public API (thread-safe) -----------------------------------------
    def latest(self):
        """(seq, snapshot) — safe to read from any thread."""
        return self._latest

    def submit(self, fn) -> Future:
        """Run fn inside the controller thread, in queue order."""
        fut = Future()
        try:
            self.queue.put_nowait(("command", fn, fut))
        except queue.Full:
            raise ControllerError("controller busy")
        return fut

    # ---- commands (run inside controller thread) ---------------------------
    def set_mode(self, mode):
        self.lighting.set_mode(mode)
        self.db.log_event("MODE", mode)
        return {"mode": mode}

    def reconcile(self, count, reason):
        if self.hub.faults() or self.fsm.busy or self.d or self.u:
            raise ControllerError("sensors unhealthy or doorway busy; try again")
        self.occ.reconcile(count, reason)
        self._settle_until = time.monotonic() + cfg.PIR_SETTLE_S
        self.hub.queue_overflowed = False
        self.db.log_event("RECONCILE", f"{count}: {reason}")
        return {"count": count, "state": TRUSTED}

    def set_capacity(self, capacity):
        self.occ.capacity = capacity
        self.db.set_setting("capacity", capacity)
        self.db.log_event("CONFIG", f"capacity = {capacity}")
        return {"capacity": capacity}

    def set_off_delay(self, seconds):
        self.off_delay_s = seconds
        self.db.set_setting("off_delay_s", seconds)
        self.db.log_event("CONFIG", f"switch-off delay = {seconds} s")
        return {"seconds": seconds}

    def set_energy_config(self, lamp_w, overhead_w):
        self.energy.lamp_w, self.energy.overhead_w = lamp_w, overhead_w
        self.db.set_setting("lamp_w", lamp_w)
        self.db.set_setting("overhead_w", overhead_w)
        self.db.log_event("CONFIG", f"energy assumptions: lamp {lamp_w} W, system {overhead_w} W")
        return self.energy.config()

    # ---- alerts (uncertainty / capacity streams) ---------------------------
    @property
    def alert_seq(self):
        return self._alert_seq

    def _alert(self, kind, detail):
        self._alert_seq += 1
        self._alerts.append({"seq": self._alert_seq, "kind": kind, "time": utc_now(), "detail": detail})

    def alerts_since(self, kind, seq):
        return [e for e in list(self._alerts) if e["seq"] > seq and e["kind"] == kind]

    def _sensors(self):
        h = self.hub
        return {"ultrasonic1": h.us[0].status(), "ultrasonic2": h.us[1].status(),
                "irLeft": {"obstacle": h.ir_left.obstacle_detected},
                "irRight": {"obstacle": h.ir_right.obstacle_detected},
                "pir": {"motion": h.pir.motion_detected}}

    # ---- lifecycle ----------------------------------------------------------
    def start(self):
        self._step(time.monotonic())
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2)
        self.energy.flush()

    def _run(self):
        while not self._stop.is_set():
            try:
                item = self.queue.get(timeout=0.1)
            except queue.Empty:
                item = None
            try:
                if item and item[0] == "sample":
                    _, _, self.d, self.u = item
                    log.info("ZONES  D(door)=%d  U(inner)=%d", self.d, self.u)
                elif item and item[0] == "command":
                    self._run_command(item)
                self._step(time.monotonic())
            except Exception:
                log.exception("controller step failed")

    @staticmethod
    def _run_command(item):
        _, fn, fut = item
        try:
            fut.set_result(fn())
        except Exception as exc:
            fut.set_exception(exc)

    # ---- one control iteration ---------------------------------------------
    def _step(self, now):
        if now - self._last_step > cfg.MONITOR_GAP_S:
            self.occ.set_uncertain("monitoring gap")
        self._last_step = now
        if self.hub.queue_overflowed:
            self.hub.queue_overflowed = False
            self.occ.set_uncertain("queue overflow")

        for event in self.fsm.update(now, self.d, self.u):
            self._apply(event)
        faults = self.hub.faults()
        if faults:
            self.occ.set_uncertain("sensor fault: " + ",".join(faults))
        self._watch_pir(now)
        count = self.occ.count
        empty = count == 0 and not self.d and not self.u and not self.fsm.busy
        if not empty:
            self._empty_since = None
        elif self._empty_since is None:
            self._empty_since = now
        vacant = empty and now - self._empty_since >= self.off_delay_s     # count only: PIR is not used
        lamp_on = self.lighting.update(pending=self.fsm.busy or self.d or self.u, count=count, vacant=vacant)
        self.energy.tick(now, lamp_on)
        self._publish(now, lamp_on)

    def _apply(self, event):
        log.info("event %s %s", event.kind, event.detail)
        self.db.log_event(event.kind, event.detail)
        if event.kind == ENTRY:
            self.occ.entry()
        elif event.kind == EXIT:
            self.occ.exit()
        elif event.kind == UNCERTAIN:
            self.occ.set_uncertain(event.detail)

    def _watch_pir(self, now):
        """The PIR only CONFIRMS the doorway count; it never changes it. Motion while the count
        is 0 (with no crossing to explain it) just marks the count as unverified."""
        if self.hub.pir.pop_rising():
            self._pir_seen = now
        if self.d or self.u or self.fsm.busy:
            self._last_boundary = now
            return                                   # a crossing is in progress; judge it afterwards
        if now < self._settle_until:                 # just started or reconciled: ignore PIR
            self._pir_seen = float("-inf")
            return
        if self._pir_seen == float("-inf"):
            return
        seen, self._pir_seen = self._pir_seen, float("-inf")
        if (self.occ.count == 0 and self.occ.trusted
                and seen - self._last_boundary > cfg.PIR_CONTRADICTION_GRACE_S):
            reason = "PIR motion with count 0: a person may be uncounted"
            self.occ.set_uncertain(reason)
            self.db.log_event("UNCERTAIN", reason)

    def _publish(self, now, lamp_on):
        occ, mode = self.occ, self.lighting.mode
        free = occ.count == 0
        over = occ.over_capacity
        fingerprint = (occ.count, occ.state, occ.reason, mode, lamp_on, free, occ.capacity, self.off_delay_s)
        changed = fingerprint != self._last_fp
        if changed:
            self._last_fp, self._seq = fingerprint, self._seq + 1
            log.info("STATE  count=%d %s (%s) mode=%s lamp=%s free=%s",
                     occ.count, occ.state, occ.reason, mode, "ON" if lamp_on else "OFF", free)
        if now - getattr(self, "_last_alive", 0.0) >= 10:
            self._last_alive = now
            log.info("alive  count=%d %s faults=%s pir=%d fsm=%s", occ.count, occ.state,
                     self.hub.faults() or "none", self.hub.pir.motion_detected, self.fsm.state)
        if self._prev_trusted and not occ.trusted:
            self._alert("uncertainty", occ.reason)
        if over and not self._prev_over:
            self._alert("capacityAlert", f"{occ.count} of {occ.capacity} people")
        self._prev_trusted, self._prev_over = occ.trusted, bool(over)
        if changed or now - self._last_log_t >= 60:
            self.db.log_state(occ.count, occ.state, mode, lamp_on)
            self._last_log_t = now
        if changed or now - self._last_snap_t >= 1.0:
            self._last_snap_t = now
            self._latest = (self._seq, {
                "occupancy": {"count": occ.count, "updatedAt": occ.updated_at},
                "confidence": {"state": occ.state, "reason": occ.reason,
                               "updatedAt": occ.updated_at},
                "isFree": {"free": free},
                "lightsOn": {"on": lamp_on},
                "overCapacity": {"over": over, "capacity": occ.capacity},
                "mode": {"mode": mode},
                "energySaved": self.energy.summary(),
                "capacity": {"capacity": occ.capacity},
                "offDelay": {"seconds": self.off_delay_s},
                "sensors": self._sensors()})
        room = "FULL" if occ.count >= occ.capacity else ("FREE" if occ.count == 0 else "OCCUPIED")
        override = "" if mode == "AUTO" else f" {MODE_SHORT[mode]}"
        self.display.show(f"Occ {occ.count}/{occ.capacity}{override}", f"{room} L:{'ON' if lamp_on else 'OFF'}")
