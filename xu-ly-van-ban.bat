@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "THUMUC=%~1"
if "%THUMUC%"=="" (
  echo Keo tha thu muc chua file Word/PDF vao cua so nay roi bam Enter:
  set /p "THUMUC="
)
set "THUMUC=%THUMUC:"=%"
python tools\xu-ly-hang-loat.py "%THUMUC%"
if exist bao-cao-kiem-tra.xlsx start "" bao-cao-kiem-tra.xlsx
echo.
echo Xem file Excel vua mo: sua cac cot tieu de mau xanh duong neu can, luu lai, roi chay ap-dung-bao-cao.bat
pause
