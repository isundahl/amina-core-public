@echo off
:: sync_public.bat — push a sanitized copy of main to the public repository
::
:: SETUP (one-time):
::   git remote add public <your-public-repo-url>
::   e.g. git remote add public https://github.com/yourname/amina-core-public.git
::
:: USAGE:
::   scripts\sync_public.bat

cd /d C:\Users\Ian\Desktop\amina-core

:: Verify we're on main
for /f %%i in ('git branch --show-current') do set CURRENT_BRANCH=%%i
if /i not "%CURRENT_BRANCH%"=="main" (
    echo ERROR: Must be on main branch to sync. Current: %CURRENT_BRANCH%
    exit /b 1
)

:: Verify working tree is clean
git diff-index --quiet HEAD --
if %ERRORLEVEL% neq 0 (
    echo ERROR: Working tree has uncommitted changes. Commit or stash first.
    exit /b 1
)

echo [sync] Creating public branch from main...
git branch -D public 2>nul
git checkout -b public

:: Remove private files from public branch tracking
echo [sync] Removing private files...
git rm --cached NOTES.md 2>nul
git rm --cached DAILY_REVIEW.md 2>nul
git rm --cached CLAUDE.md 2>nul
git rm --cached -r .claude/ 2>nul
git rm --cached scripts/claude-daily-review.bat 2>nul
git rm --cached data/tickets.json
git rm --cached user_registry.json

:: Replace voices_config.json with the sanitized example
echo [sync] Replacing voices_config.json with example...
copy /Y models\OmniVoice\voices_config.example.json models\OmniVoice\voices_config.json
git add models\OmniVoice\voices_config.json

:: Merge .gitignore.public into .gitignore so stripped files stay gone
echo [sync] Updating .gitignore for public branch...
type .gitignore > .gitignore.tmp
echo. >> .gitignore.tmp
type .gitignore.public >> .gitignore.tmp
copy /Y .gitignore.tmp .gitignore
del .gitignore.tmp
git add .gitignore

:: Commit
git commit -m "Public branch sync V1.0"

:: Push to public remote
echo [sync] Pushing to public remote...
git push public public:main --force
if %ERRORLEVEL% neq 0 (
    echo WARNING: Push failed. Did you set up the public remote?
    echo   git remote add public ^<your-public-repo-url^>
)

:: Return to main
echo [sync] Returning to main...
git checkout main
git branch -D public

echo [sync] Done.
