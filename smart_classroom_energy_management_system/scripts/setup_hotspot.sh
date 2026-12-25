#!/bin/sh
# Fallback Wi-Fi hotspot so the dashboard works with no existing network (Pi OS Bookworm).
# Usage: ./setup_hotspot.sh [SSID] [PASSWORD, at least 8 characters]
SSID="${1:-SmartClassroom}"; PASS="${2:-classroom123}"
sudo nmcli con delete SmartClassroomAP 2>/dev/null || true
sudo nmcli con add type wifi ifname wlan0 con-name SmartClassroomAP ssid "$SSID" \
  802-11-wireless.mode ap 802-11-wireless.band bg ipv4.method shared \
  wifi-sec.key-mgmt wpa-psk wifi-sec.psk "$PASS" \
  connection.autoconnect yes connection.autoconnect-priority -10
echo "Hotspot '$SSID' created (password: $PASS)."
echo "It starts at boot when no known Wi-Fi is in range. Dashboard on it: https://10.42.0.1:8443/ui"
echo "To test now (drops your current Wi-Fi): sudo nmcli con up SmartClassroomAP"
