"""Compose (WoT): merge several classroom Things into one view, driven by their Thing Descriptions.
Usage: python3 compose.py https://room-a.example https://room-b.example [--watch]"""
import json
import ssl
import sys
import time
import urllib.error
import urllib.request


def get(url):
    try:
        return json.load(urllib.request.urlopen(url, timeout=8))
    except (ssl.SSLError, urllib.error.URLError) as exc:          # self-signed LAN certificate
        if "CERTIFICATE" not in str(exc).upper():
            raise
        return json.load(urllib.request.urlopen(url, timeout=8, context=ssl._create_unverified_context()))


def read(td, prop):
    return get(td["properties"][prop]["forms"][0]["href"])      # follow the link the TD declares


def summarise(base):
    td = get(base.rstrip("/") + "/.well-known/wot")              # Find
    return {"url": base, "free": read(td, "isFree")["free"], "count": read(td, "occupancy")["count"],
            "capacity": read(td, "capacity")["capacity"], "verified": read(td, "confidence")["state"] == "TRUSTED"}


def show(urls):
    rooms = []
    for u in urls:
        try:
            rooms.append(summarise(u))
        except Exception as exc:
            print(f"  {u}: unreachable ({exc})")
    for r in rooms:
        state = "FREE" if r["free"] else ("UNKNOWN" if r["free"] is None else "OCCUPIED")
        print(f"  {state:<9} {r['count']}/{r['capacity']}{'' if r['verified'] else ' (unverified)'}  {r['url']}")
    free = [r for r in rooms if r["free"]]
    print("  First free room:", free[0]["url"] if free else "none right now")


if __name__ == "__main__":
    urls = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not urls:
        sys.exit(__doc__)
    while True:
        print(time.strftime("\n%H:%M:%S"))
        show(urls)
        if "--watch" not in sys.argv:
            break
        time.sleep(5)
