#!/bin/sh
# Installs cloudflared (outbound tunnel for the public link). Needs internet once.
set -e
ARCH=$(dpkg --print-architecture)     # arm64 or armhf
curl -L -o /tmp/cloudflared.deb "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-$ARCH.deb"
sudo dpkg -i /tmp/cloudflared.deb
cloudflared --version
echo "Done. Restart the system: the public link is printed at start-up."
