#!/bin/sh
# Runs Smart Classroom at every boot, independent of SSH. Usage: ./install_service.sh
set -e
DIR="$(cd "$(dirname "$0")/.." && pwd)"
sudo tee /etc/systemd/system/smartclassroom.service >/dev/null <<EOF
[Unit]
Description=Smart Classroom
After=network.target
[Service]
User=$(id -un)
WorkingDirectory=$DIR
ExecStart=$DIR/.venv/bin/python main.py
Restart=always
RestartSec=5
[Install]
WantedBy=multi-user.target
EOF
sudo systemctl daemon-reload
sudo systemctl enable --now smartclassroom
echo "Installed. Links and token: journalctl -u smartclassroom -n 30 --no-pager"
