"""IR-only test. Run:  python3 ir_check.py   (Ctrl+C to stop)
Prints a line every time either IR module changes, and shows the raw pin level."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import time

from gpiozero import DigitalInputDevice

import config as cfg

NAMES = {"IR-L": cfg.IR_LEFT, "IR-R": cfg.IR_RIGHT}


def main():
    pins = {n: DigitalInputDevice(p, pull_up=True, bounce_time=cfg.IR_DEBOUNCE_S)
            for n, p in NAMES.items()}
    print(f"IR-L=GPIO{cfg.IR_LEFT}  IR-R=GPIO{cfg.IR_RIGHT}.  Wave a hand 2-10 cm in front of each module.")
    print("OBSTACLE = pin LOW (module sees something), clear = pin HIGH.\n")
    last = {}
    try:
        while True:
            for name, dev in pins.items():
                seen = dev.is_active                     # True when pin is LOW
                if last.get(name) != seen:
                    last[name] = seen
                    print(f"{time.strftime('%H:%M:%S')}  {name}: "
                          f"{'OBSTACLE' if seen else 'clear   '}  (pin level {0 if seen else 1})")
            time.sleep(0.01)
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        for dev in pins.values():
            dev.close()


if __name__ == "__main__":
    main()
