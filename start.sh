#!/bin/sh
cd "$(dirname "$0")"
pip install -r requirements.txt
export HTTPS=1
# export ADMIN_PASSWORD=원하는번호
python3 app.py
