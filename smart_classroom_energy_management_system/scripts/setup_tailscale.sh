#!/bin/sh
# Permanent public address (free, no domain needed) using Tailscale Funnel. Needs internet.
set -e
DIR="$(cd "$(dirname "$0")/.." && pwd)"
command -v tailscale >/dev/null || curl -fsSL https://tailscale.com/install.sh | sh
sudo tailscale up
sudo tailscale funnel --bg https+insecure://localhost:8443
NAME=$(tailscale status --json | python3 -c "import sys,json; print(json.load(sys.stdin)['Self']['DNSName'].rstrip('.'))")
mkdir -p "$DIR/data"
echo "https://$NAME" > "$DIR/data/public_url"
echo "Permanent public link: https://$NAME/ui   (restart the system to show it in the dashboard)"
