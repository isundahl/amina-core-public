@echo off
:: Navigate to your project folder
cd /d "C:\Users\Ian\Desktop\amina-core"

:: Activate the virtual environment (adjust 'venv' if your folder is named differently)
call venv\Scripts\activate

:: Launch Amina
echo Starting Amina...
python src\main_service.py

:: Keep window open if it crashes
pause