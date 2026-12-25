"""Access + Find: public HTTPS tunnel (Cloudflare) and local discovery (mDNS-SD)."""
import logging
import re
import shutil
import socket
import subprocess
import threading

import config as cfg
from netinfo import print_link

log = logging.getLogger(__name__)
QUICK = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")


class Tunnel:
    """Outbound-only tunnel: no router settings, no port forwarding, valid HTTPS certificate."""

    def __init__(self, port):
        self.port, self.url = port, None
        self._proc, self._stop = None, threading.Event()

    def start(self):
        if cfg.PUBLIC_URL and not cfg.TUNNEL_TOKEN:        # fixed address supplied (e.g. Tailscale Funnel)
            self._publish(cfg.PUBLIC_URL.rstrip("/"))
            return
        if not shutil.which("cloudflared"):
            log.warning("Remote access is off: cloudflared not installed (run scripts/install_remote.sh)")
            return
        threading.Thread(target=self._run, daemon=True).start()

    def stop(self):
        self._stop.set()
        if self._proc:
            self._proc.terminate()

    def _command(self):
        base = ["cloudflared", "tunnel", "--no-autoupdate"]
        if cfg.TUNNEL_TOKEN:
            return base + ["run", "--token", cfg.TUNNEL_TOKEN]
        return base + ["--url", f"https://localhost:{self.port}", "--no-tls-verify"]

    def _publish(self, url):
        self.url = url
        log.info("public link: %s/ui", url)
        print_link("PUBLIC LINK (works from anywhere, share it)", url + "/ui")

    def _run(self):
        while not self._stop.is_set():
            try:
                self._proc = subprocess.Popen(self._command(), stdout=subprocess.DEVNULL,
                                              stderr=subprocess.PIPE, text=True)
                if cfg.TUNNEL_TOKEN and cfg.PUBLIC_URL:
                    self._publish(cfg.PUBLIC_URL.rstrip("/"))
                for line in self._proc.stderr:
                    found = QUICK.search(line)
                    if found and not cfg.TUNNEL_TOKEN and "api.trycloudflare" not in found.group(0):
                        self._publish(found.group(0))
                self._proc.wait()
            except OSError as exc:
                log.warning("tunnel failed: %s", exc)
            self.url = None
            self._stop.wait(15)                 # no internet or tunnel dropped: retry


def advertise(ips, port):
    """Find: announce the Thing on the local network (_wot._tcp). Returns a stop function."""
    noop = lambda: None
    if not ips:
        return noop
    try:
        from zeroconf import ServiceInfo, Zeroconf
        host = socket.gethostname()
        info = ServiceInfo("_wot._tcp.local.", f"{host} Smart Classroom._wot._tcp.local.",
                           addresses=[socket.inet_aton(ip) for ip in ips], port=port,
                           properties={"td": "/.well-known/wot", "type": "Thing", "scheme": "https"},
                           server=f"{host}.local.")
        zc = Zeroconf()
        zc.register_service(info)
        return lambda: (zc.unregister_service(info), zc.close())
    except Exception as exc:
        log.warning("local discovery off: %s", exc)
        return noop
