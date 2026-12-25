"""Lighting-mode logic. `lamp` is a devices.led.LEDDevice."""
MODES = ("AUTO", "FORCE_ON", "FORCE_OFF")


class LightingController:
    """AUTO: lamp on while the count is above 0 (or someone is crossing); off once the room has been empty for the delay."""

    def __init__(self, lamp):
        self.lamp, self.mode = lamp, "AUTO"
        self.lamp.on()                      # start lit; switched off once the room has been empty for the delay

    def set_mode(self, mode):
        if mode not in MODES:
            raise ValueError(f"mode must be one of {MODES}")
        self.mode = mode

    def update(self, *, pending, count, vacant) -> bool:
        if self.mode == "FORCE_ON":
            want = True
        elif self.mode == "FORCE_OFF":
            want = False
        elif pending or count > 0:
            want = True
        elif vacant:
            want = False
        else:
            want = self.lamp.is_on          # count is 0 but the delay has not elapsed: keep
        self.lamp.on() if want else self.lamp.off()
        return want
