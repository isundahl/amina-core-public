@echo off
:: Navigate to your project folder
cd /d "C:\Users\Ian\Desktop\amina-core"

:: Force Python to use UTF-8 for all file I/O (prevents cp1252 encoding errors)
set PYTHONUTF8=1

:: Activate the virtual environment (adjust 'venv' if your folder is named differently)
call venv\Scripts\activate

:: Launch Amina
echo Starting Amina...
python src\main_service.py

:: Keep window open if it crashes
pause