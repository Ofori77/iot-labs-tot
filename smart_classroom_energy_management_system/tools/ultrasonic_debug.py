"""Raw ultrasonic diagnostic (no calibration). Run:  python3 ultrasonic_debug.py
Point each module at a wall/box 20-100 cm away while testing."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import time

from gpiozero import DigitalInputDevice, DigitalOutputDevice

import config as cfg

MODULES = [("US1", cfg.US1_TRIG, cfg.US1_ECHO), ("US2", cfg.US2_TRIG, cfg.US2_ECHO)]


def one_shot(trig, echo):
    """Returns (idle_level, rose, width_cm)."""
    idle = echo.value
    trig.on(); time.sleep(0.00002); trig.off()
    deadline = time.perf_counter() + 0.040
    while echo.value == 0:                       # wait for echo to go HIGH
        if time.perf_counter() > deadline:
            return idle, False, None
    t0 = time.perf_counter()
    while echo.value == 1:                       # wait for echo to go LOW
        if time.perf_counter() > deadline + 0.040:
            return idle, True, None              # stuck HIGH
    return idle, True, (time.perf_counter() - t0) * 34300 / 2


def main():
    for name, trig_pin, echo_pin in MODULES:
        trig, echo = DigitalOutputDevice(trig_pin), DigitalInputDevice(echo_pin, pull_up=False)
        print(f"\n{name}: TRIG=GPIO{trig_pin} ECHO=GPIO{echo_pin}")
        results = []
        for _ in range(8):
            results.append(one_shot(trig, echo))
            time.sleep(0.07)
        for idle, rose, cm in results:
            print(f"  idle={idle}  echo_rose={rose}  distance={'%.1f cm' % cm if cm else '-'}")
        good = sum(1 for _, _, cm in results if cm)
        if good >= 4:
            print(f"  -> {name} OK")
        elif any(r for _, r, _ in results):
            print(f"  -> {name}: echo rises but never falls/invalid: check GND, aim (2-400 cm), converter")
        else:
            print(f"  -> {name}: NO echo seen. Check 5V on VCC, TRIG/ECHO not swapped, "
                  "converter LV=3.3V/HV=5V/GND, and the converter channel on ECHO")
        trig.close(); echo.close()


if __name__ == "__main__":
    main()
