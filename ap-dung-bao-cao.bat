@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Nho DONG file Excel truoc khi chay.
python tools\xu-ly-hang-loat.py --ap-dung
pause
