import time

from gpiozero import DigitalInputDevice

import config as cfg


class IRDevice:
    """KY-032 reflective IR module. OUT is LOW when an obstacle is seen.
    With pull_up=True gpiozero reports is_active=True when the pin is LOW.
    A short hold keeps brief edge-of-range flashes from being missed."""

    def __init__(self, pin):
        self._input = DigitalInputDevice(pin, pull_up=True, bounce_time=cfg.IR_DEBOUNCE_S)
        self._last_seen = float("-inf")
        self._input.when_activated = self._on_seen

    def _on_seen(self):
        self._last_seen = time.monotonic()

    @property
    def obstacle_detected(self):
        return self._input.is_active or (time.monotonic() - self._last_seen < cfg.IR_HOLD_S)

    def close(self):
        self._input.close()
