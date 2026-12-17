@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo === Cai dat cong cu xu ly van ban (chi can chay 1 lan) ===
where python >nul 2>nul || (echo Chua cai Python. Tai tai https://www.python.org/downloads/ va tick "Add python.exe to PATH". & pause & exit /b 1)
python -m pip install --upgrade pymupdf python-docx openpyxl pillow pywin32
echo.
where tesseract >nul 2>nul && (echo Da co Tesseract OCR.) || (if exist "C:\Program Files\Tesseract-OCR\tesseract.exe" (echo Da co Tesseract OCR.) else (echo CHUA CO Tesseract OCR - chi can khi co PDF ban quet. Tai: https://github.com/UB-Mannheim/tesseract/wiki - khi cai nho chon them ngon ngu Vietnamese.))
echo.
echo Xong. Lan sau chi can keo tha thu muc van ban vao file xu-ly-van-ban.bat
pause
