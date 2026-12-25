# Smart Classroom Occupancy & Energy Management (Raspberry Pi 4B)

## Run
```
source .venv/bin/activate
python main.py
```
That is the whole system: counting, lamp, LCD, dashboard, public link and discovery. The manager token and the HTTPS certificate are created automatically on first run (token saved in `data/manager_token`). The console prints the links, a QR code and the token. Keep the doorway empty until calibration finishes.

## First-time setup
1. `sudo apt update && sudo apt install -y python3-venv python3-lgpio i2c-tools openssl`
2. Enable I2C: `sudo raspi-config` > Interface Options > I2C
3. `python3 -m venv --system-site-packages .venv && source .venv/bin/activate && pip install -r requirements.txt`

## Project layout
| Path | Purpose |
|---|---|
| `main.py` | Starts everything |
| `config.py` | Pins, thresholds, timings, capacity, power assumptions |
| `devices/` | gpiozero/RPLCD drivers: IR, ultrasonic, PIR, LED, LCD |
| `sensors.py`, `counter_fsm.py`, `occupancy.py`, `lighting.py`, `controller.py` | Counting logic, trust state, lamp, control loop |
| `database.py`, `energy.py` | SQLite history and energy accounting |
| `web_thing.py`, `thing_description.py`, `static/` | REST + WebSocket API, Thing Description, dashboard |
| `netinfo.py`, `remote.py` | Links/QR code, public tunnel, local discovery |
| `scripts/` | Optional one-time setup: `install_service.sh` (start at boot), `install_remote.sh` (public link), `setup_hotspot.sh` (no-Wi-Fi hotspot) |
| `tools/` | Optional bench tests (`sensor_check.py`, `ir_check.py`, `ultrasonic_debug.py`) and `compose.py` (merge several rooms) |
| `tests/` | FSM unit tests: `python3 -m unittest discover tests` |

## Access, Find, Share, Compose
- **Access:** run `scripts/install_remote.sh` once, restart, and a public HTTPS link is printed. `REMOTE_ACCESS=0` turns it off. Fixed address: set `TUNNEL_TOKEN` and `PUBLIC_URL`.
- **Find:** `/.well-known/wot` and `/things` return the Thing Description; the Pi announces `_wot._tcp` locally.
- **Share:** the dashboard's Share button; managers can create expiring manager links (System tab).
- **Compose:** `python3 tools/compose.py <url1> <url2> --watch`.

## Permanent public address (the free Cloudflare link changes at every restart)
- **Recommended, free, no domain:** `./scripts/setup_tailscale.sh`. It installs Tailscale, signs in, publishes the dashboard with Funnel and saves the fixed `https://<pi-name>.<tailnet>.ts.net` address in `data/public_url`. Restart the system once.
- **Own domain:** create a named Cloudflare tunnel (Zero Trust > Networks > Tunnels), point its public hostname at `https://localhost:8443` with *No TLS Verify*, then save `data/tunnel_token` and `data/public_url` (one line each).

## Wiring (BCM numbering)
| Part | Signal | GPIO | Notes |
|---|---|---|---|
| Ultrasonic 1 | TRIG / ECHO | 23 / 24 | 5 V supply; ECHO through a level converter or divider |
| Ultrasonic 2 | TRIG / ECHO | 27 / 22 | same |
| IR left / right | OUT | 5 / 6 | 3.3 V supply, LOW = obstacle |
| PIR | OUT | 17 | confirmation only, never changes the count |
| LED lamp | anode via resistor | 18 | 220 ohm to 1 kohm |
| LCD 16x2 (I2C) | SDA / SCL | 2 / 3 | address 0x27 in `config.py` |

## Secrets
`data/` (token, database, public-link settings) and `certs/` are created at run time and are git-ignored. Never commit them.

