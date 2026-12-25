import logging
import statistics
import threading
import time

from gpiozero import DigitalInputDevice, DigitalOutputDevice

import config as cfg

log = logging.getLogger(__name__)


class UltrasonicDevice:
    """HC-SR04 aimed at the floor. 'obstructed' = distance dropped below baseline.
    Triggers are driven by us (not gpiozero's DistanceSensor) so the two modules
    can be alternated and never cross-talk."""

    def __init__(self, name, trig_pin, echo_pin):
        self.name = name
        self.baseline = None
        self._raw, self._last_obs = False, float("-inf")
        self.fault = False
        self.misses = 0
        self.last_cm = None
        self._t_rise = None
        self._distance = None
        self._event = threading.Event()
        self._trig = DigitalOutputDevice(trig_pin, initial_value=False)
        self._echo = DigitalInputDevice(echo_pin, pull_up=False)
        self._echo.when_activated = self._on_rise
        self._echo.when_deactivated = self._on_fall

    @property
    def obstructed(self):
        """Raw obstruction, held briefly so a quick pass between two readings is not lost."""
        return self._raw or time.monotonic() - self._last_obs < cfg.US_HOLD_S

    def _on_rise(self):
        self._t_rise = time.perf_counter()

    def _on_fall(self):
        if self._t_rise is None:
            return
        width_s = time.perf_counter() - self._t_rise
        self._distance = width_s * 34300 / 2            # cm (speed of sound 343 m/s)
        self._t_rise = None
        self._event.set()

    def measure(self):
        """One reading in cm, or None if the echo is missing/invalid."""
        self._event.clear()
        self._distance = self._t_rise = None
        self._trig.on()
        time.sleep(0.00002)                             # >= 10 us trigger pulse
        self._trig.off()
        if not self._event.wait(cfg.US_ECHO_TIMEOUT_S):
            return None
        d = self._distance
        if d is None or not cfg.US_MIN_VALID_CM <= d <= cfg.US_MAX_VALID_CM:
            return None
        return d

    def calibrate(self):
        readings = []
        for _ in range(cfg.US_CALIBRATION_READINGS):
            d = self.measure()
            if d is not None:
                readings.append(d)
            time.sleep(cfg.US_GUARD_S)
        if len(readings) < cfg.US_CALIBRATION_READINGS // 2:
            raise RuntimeError(f"{self.name}: calibration failed (check wiring/level converter/aim)")
        self.baseline = statistics.median(readings)
        log.info("%s floor baseline = %.1f cm", self.name, self.baseline)

    def poll(self):
        """Take one reading and update obstruction state with hysteresis."""
        d = self.measure()
        self.last_cm = d
        if d is None:                       # missing echo is a fault, NOT a clear reading
            self.misses += 1
            if self.misses >= cfg.US_FAULT_MISSES:
                self.fault = True
            return
        self.misses, self.fault = 0, False
        drop = self.baseline - d
        limit = cfg.US_CLEAR_DROP_CM if self._raw else cfg.US_OBSTRUCT_DROP_CM
        frac = cfg.US_CLEAR_FRACTION if self._raw else cfg.US_OBSTRUCT_FRACTION
        self._raw = drop > min(limit, self.baseline * frac)
        if self._raw:
            self._last_obs = time.monotonic()

    def status(self) -> dict:
        r = lambda v: None if v is None else round(v, 1)
        return {"distanceCm": r(self.last_cm), "baselineCm": r(self.baseline),
                "obstructed": self.obstructed, "fault": self.fault}

    def close(self):
        self._echo.close()
        self._trig.close()
