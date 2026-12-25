"""Network helpers: find the Pi's addresses and print clickable links."""
import socket
import subprocess
import time


def local_ips() -> list:
    try:
        out = subprocess.run(["hostname", "-I"], capture_output=True, text=True, timeout=3).stdout.split()
    except Exception:
        return []
    return [ip for ip in out if ip.count(".") == 3]


def wait_for_ips(timeout=15) -> list:
    end = time.time() + timeout
    while True:
        ips = local_ips()
        if ips or time.time() > end:
            return ips
        time.sleep(1)


def print_link(label, url):
    print("\n" + "=" * 64 + f"\n {label}\n   {url}\n" + "=" * 64)
    try:
        import qrcode
        qr = qrcode.QRCode(border=1)
        qr.add_data(url)
        qr.print_ascii(invert=True)
    except Exception:
        pass


def banner(ips, port, token):
    host = socket.gethostname()
    links = [f"https://{ip}:{port}/ui" for ip in ips] + [f"https://{host}.local:{port}/ui"]
    print("\n" + "=" * 64)
    print(" SMART CLASSROOM IS RUNNING. Open or share one of these links:")
    for link in links:
        print("   " + link)
    print(f" Thing Description (Web of Things): https://{ips[0] if ips else 'localhost'}:{port}/")
    print(f" Manager token: {token}")
    if not ips:
        print(" No network found: counting, lamp and LCD still work. See scripts/setup_hotspot.sh.")
    print("=" * 64 + "\n")
    try:
        import qrcode
        qr = qrcode.QRCode(border=1)
        qr.add_data(links[0])
        qr.print_ascii(invert=True)
    except Exception:
        pass
