import logging
import time

from RPLCD.i2c import CharLCD

log = logging.getLogger(__name__)


class LCDDevice:
    def __init__(self, address, columns=16, rows=2):
        self._lcd = CharLCD("PCF8574", address=address, port=1,
                            cols=columns, rows=rows, charmap="A00")
        self._columns = columns
        self._last_text = None

    def startup(self):
        self._lcd.backlight_enabled = True
        self._lcd.clear()
        self._lcd.cursor_pos = (0, 4)
        self._lcd.write_string("Welcome")
        self._lcd.cursor_pos = (1, 2)
        self._lcd.write_string("bharrisn/tot")
        time.sleep(2)
        self._lcd.clear()
        self._last_text = None

    def show(self, line1, line2):
        """Write two rows; only touches the LCD when the text changes."""
        row1 = line1[:self._columns].ljust(self._columns)
        row2 = line2[:self._columns].ljust(self._columns)
        if row1 + row2 == self._last_text:
            return
        try:
            self._lcd.cursor_pos = (0, 0)
            self._lcd.write_string(row1)
            self._lcd.cursor_pos = (1, 0)
            self._lcd.write_string(row2)
            self._last_text = row1 + row2
        except OSError as exc:
            log.warning("LCD write failed: %s", exc)

    def close(self):
        self._lcd.backlight_enabled = False
        self._lcd.clear()
        self._lcd.close()


class NullLCD:
    """Used when the LCD is disabled or missing, so the system still runs."""
    def startup(self): pass
    def show(self, line1, line2): pass
    def close(self): pass


def make_lcd(enabled, address, columns, rows):
    if not enabled:
        return NullLCD()
    try:
        return LCDDevice(address, columns, rows)
    except Exception as exc:
        log.warning("LCD unavailable (%s); continuing without it", exc)
        return NullLCD()
