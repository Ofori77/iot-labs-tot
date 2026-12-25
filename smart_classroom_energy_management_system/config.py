"""Central configuration. Every tunable number lives here (BCM numbering, Table I)."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).parent

# ---- GPIO pins (BCM) -------------------------------------------------------
US1_TRIG, US1_ECHO = 23, 24
US2_TRIG, US2_ECHO = 27, 22
IR_LEFT, IR_RIGHT = 5, 6          # KY-032 OUT: LOW = obstacle detected
PIR_PIN = 17                      # HIGH = motion
LED_PIN = 26                      # demonstration lamp
LCD_I2C_ADDRESS = 0x27            # try 0x3F if the LCD stays blank
LCD_COLUMNS, LCD_ROWS = 16, 2
LCD_ENABLED = True

# ---- Sensors ---------------------------------------------------------------
IR_DEBOUNCE_S = 0.005             # ignore IR pulses shorter than 5 ms
IR_HOLD_S = 0.15                  # keep D active this long after the last IR detection
US_GUARD_S = 0.065                # pause after each ultrasonic reading (>60 ms datasheet)
US_ECHO_TIMEOUT_S = 0.030
US_MIN_VALID_CM, US_MAX_VALID_CM = 2, 400
US_CALIBRATION_READINGS = 15      # floor readings taken at start-up (doorway must be empty)
US_OBSTRUCT_DROP_CM = 30          # distance shortens by this much => zone occupied
US_CLEAR_DROP_CM = 15             # ...and must recover to this to count as clear (hysteresis)
US_OBSTRUCT_FRACTION = 0.35       # drop is also capped at this fraction of the floor distance
US_CLEAR_FRACTION = 0.15          # (so short bench distances still work)
US_HOLD_S = 0.25                  # keep U active this long after the last obstruction (brief passes)
US_FAULT_MISSES = 5               # consecutive missing echoes => sensor fault
SAMPLER_PERIOD_S = 0.02

# ---- Crossing FSM ----------------------------------------------------------
TRANSIT_WINDOW_S = 3.0            # max time between first and second boundary
CLEAR_TIMEOUT_S = 6.0             # max time to finish clearing after both boundaries seen
REARM_CLEAR_S = 0.5               # both zones must stay clear this long to re-arm
BLOCKAGE_S = 10.0                 # a zone active this long => blockage (UNCERTAIN)

# ---- Room / lighting -------------------------------------------------------
CAPACITY = 30
OFF_DELAY_S = 120                 # lamp switches off this long after the count reaches 0                 # 10 minutes without PIR motion before switch-off
PIR_CONTRADICTION_GRACE_S = 8     # PIR motion this soon after doorway activity is explained by that crossing
PIR_SETTLE_S = 30                 # after start-up or a reconcile, PIR is ignored (the manager may be in the room)
MONITOR_GAP_S = 5.0               # loop stalls longer than this are monitoring gaps
QUEUE_MAX = 500

# ---- Energy (MEASURE THESE and edit; they are assumptions) -----------------
LAMP_POWER_W = 0.02               # LED + resistor, roughly 5.9 mA at 3.3 V
SYSTEM_OVERHEAD_W = 5.0           # Pi + sensors + LCD

# ---- Web Thing -------------------------------------------------------------
HOST, PORT = "0.0.0.0", 8443
CERT_FILE = BASE_DIR / "certs" / "server.crt"
KEY_FILE = BASE_DIR / "certs" / "server.key"
MANAGER_TOKEN = ""   # filled by load_token() at start-up


def load_token() -> str:
    """MANAGER_TOKEN env var, else the saved token file, else create and save one."""
    import secrets
    token = os.environ.get("MANAGER_TOKEN", "").strip()
    if token:
        return token
    path = BASE_DIR / "data" / "manager_token"
    if path.exists():
        return path.read_text().strip()
    path.parent.mkdir(exist_ok=True)
    path.write_text(secrets.token_hex(16))
    path.chmod(0o600)
    return path.read_text()
HEARTBEAT_S = 2.0
REMOTE_ACCESS = os.environ.get("REMOTE_ACCESS", "1") == "1"   # public HTTPS link via Cloudflare Tunnel


def _opt(name):
    """Environment variable, else a one-line file data/<name>, else empty."""
    value = os.environ.get(name.upper(), "").strip()
    path = BASE_DIR / "data" / name
    return value or (path.read_text().strip() if path.exists() else "")


TUNNEL_TOKEN = _opt("tunnel_token")   # named Cloudflare tunnel (fixed address)
PUBLIC_URL = _opt("public_url")       # fixed public address (Tailscale Funnel, named tunnel, ...)
DB_PATH = BASE_DIR / "data" / "classroom.db"
