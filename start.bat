@echo off
chcp 65001 >nul
cd /d "%~dp0"
pip install -r requirements.txt
set HTTPS=1
rem set ADMIN_PASSWORD=원하는번호
python app.py
pause
