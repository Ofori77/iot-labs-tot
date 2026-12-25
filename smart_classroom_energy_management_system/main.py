"""Entry point: wires every component together and starts the HTTPS server."""
import logging
import queue
import socket
import subprocess
import time

import uvicorn

import config as cfg
from controller import RoomController
from database import Database
from devices.lcd import make_lcd
from devices.led import LEDDevice
from energy import EnergyTracker
from lighting import LightingController
from netinfo import banner, wait_for_ips
from remote import Tunnel, advertise
from sensors import SensorHub
from web_thing import create_app

log = logging.getLogger("main")


def ensure_cert(ips):
    """Create a self-signed certificate (valid for this Pi's names and addresses) once."""
    if cfg.CERT_FILE.exists() and cfg.KEY_FILE.exists():
        return
    cfg.CERT_FILE.parent.mkdir(exist_ok=True)
    host = socket.gethostname()
    names = {f"DNS:{host}", f"DNS:{host}.local", "DNS:localhost", "IP:127.0.0.1", "IP:10.42.0.1"}
    names |= {f"IP:{ip}" for ip in ips}
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "3650",
                    "-keyout", str(cfg.KEY_FILE), "-out", str(cfg.CERT_FILE), "-subj", f"/CN={host}",
                    "-addext", "subjectAltName=" + ",".join(sorted(names))],
                   check=True, capture_output=True)


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    cfg.MANAGER_TOKEN = cfg.load_token()
    q = queue.Queue(maxsize=cfg.QUEUE_MAX)         # the ordered queue
    db = Database(cfg.DB_PATH)
    lcd = make_lcd(cfg.LCD_ENABLED, cfg.LCD_I2C_ADDRESS, cfg.LCD_COLUMNS, cfg.LCD_ROWS)
    lcd.startup()
    lcd.show("Calibrating...", "Keep door clear")
    led = LEDDevice(cfg.LED_PIN)
    hub = SensorHub(q)
    lighting = LightingController(led)
    controller = RoomController(db, hub, q, lcd, lighting, EnergyTracker(db))
    tunnel, unadvertise = Tunnel(cfg.PORT), (lambda: None)
    try:
        try:
            hub.calibrate()                        # doorway must be empty now
        except RuntimeError as exc:
            lcd.show("Sensor error", str(exc)[:16])
            log.error("%s", exc)
            time.sleep(10)
            raise
        lcd.show("Finding network", "Please wait...")
        ips = wait_for_ips(15)
        ensure_cert(ips)
        if ips:
            lcd.show(ips[0], f"Port {cfg.PORT} /ui")
        else:
            lcd.show("Offline mode", "Counting locally")
        banner(ips, cfg.PORT, cfg.MANAGER_TOKEN)
        unadvertise = advertise(ips, cfg.PORT)     # Find: local discovery
        if cfg.REMOTE_ACCESS:
            tunnel.start()                         # Access: public HTTPS link
        time.sleep(5)                              # time to read the address on the LCD
        hub.start()
        controller.start()                         # works with or without any network
        uvicorn.run(create_app(controller, tunnel), host=cfg.HOST, port=cfg.PORT, log_level="warning",
                    ssl_certfile=str(cfg.CERT_FILE), ssl_keyfile=str(cfg.KEY_FILE))
    finally:
        tunnel.stop()
        unadvertise()
        controller.stop()
        hub.close()
        led.close()
        lcd.close()


if __name__ == "__main__":
    main()
