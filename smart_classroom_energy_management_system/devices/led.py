from gpiozero import LED


class LEDDevice:
    def __init__(self, pin):
        self._led = LED(pin)

    @property
    def is_on(self):
        return self._led.is_lit

    def on(self):
        self._led.on()

    def off(self):
        self._led.off()

    def close(self):
        self._led.off()
        self._led.close()
