"""Bench test for every sensor and output. Run:  python3 sensor_check.py
Keep the doorway empty at start (ultrasonic calibration). Then wave a hand at each IR
module, walk under each ultrasonic, move near the PIR. Ctrl+C to stop."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import time

import config as cfg
from devices.lcd import make_lcd
from devices.led import LEDDevice
from sensors import SensorHub


def main():
    hub = SensorHub(out_queue=None)            # threads are NOT started; we poll directly
    led = LEDDevice(cfg.LED_PIN)
    lcd = make_lcd(cfg.LCD_ENABLED, cfg.LCD_I2C_ADDRESS, cfg.LCD_COLUMNS, cfg.LCD_ROWS)
    try:
        print("LED + LCD test...")
        lcd.show("Sensor check", "LED blinking")
        for _ in range(3):
            led.on(); time.sleep(0.3); led.off(); time.sleep(0.3)

        print("Calibrating ultrasonics (keep the doorway empty)...")
        hub.calibrate()
        print("Live readings (cm). IR: 1 = obstacle seen.\n")
        while True:
            dist = []
            for us in hub.us:
                dist.append(us.measure())
                time.sleep(cfg.US_GUARD_S)
            cells = []
            for us, d in zip(hub.us, dist):
                if d is None:
                    cells.append(f"{us.name}: NO ECHO")
                else:
                    blocked = us.baseline - d > min(cfg.US_OBSTRUCT_DROP_CM, us.baseline * cfg.US_OBSTRUCT_FRACTION)
                    cells.append(f"{us.name}: {d:6.1f} (floor {us.baseline:.0f}){' BLOCKED' if blocked else ''}")
            print(f"IR-L={int(hub.ir_left.obstacle_detected)} IR-R={int(hub.ir_right.obstacle_detected)} | "
                  + " | ".join(cells) + f" | PIR={int(hub.pir.motion_detected)}")
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        hub.close()
        led.close()
        lcd.close()


if __name__ == "__main__":
    main()
