from gpiozero import MotionSensor


class PIRDevice:
    """PIR motion sensor. Also counts new motion starts (rising edges)."""

    def __init__(self, pin):
        self._sensor = MotionSensor(pin)
        self._rising = 0
        self._sensor.when_motion = self._on_motion

    def _on_motion(self):
        self._rising += 1

    @property
    def motion_detected(self):
        return self._sensor.motion_detected

    def pop_rising(self):
        """True once per new motion start since the last call."""
        seen, self._rising = self._rising > 0, 0
        return seen

    def close(self):
        self._sensor.close()
