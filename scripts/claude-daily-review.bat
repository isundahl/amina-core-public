@echo off
cd /d C:\Users\Ian\Desktop\amina-core
call venv\Scripts\activate.bat

echo [%date% %time%] Starting automated review... >> scripts\review.log
claude -p "/daily-review" --dangerously-skip-permissions >> scripts\review.log 2>&1
echo [%date% %time%] Review complete. >> scripts\review.log
