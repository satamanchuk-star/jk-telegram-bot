#!/usr/bin/env bash
set -euo pipefail

python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt

sudo cp deploy/jk_bot.service /etc/systemd/system/jk_bot.service
sudo systemctl daemon-reload
sudo systemctl enable jk_bot.service
sudo systemctl restart jk_bot.service
