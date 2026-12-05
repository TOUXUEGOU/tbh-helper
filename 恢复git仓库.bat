@echo off
REM ---------------------------------------------------------------
REM Restore git repository from tbh-helper.bundle
REM
REM Double-click this file. It restores full git history and the
REM v1.0.0 tag, then prints the next steps.
REM ---------------------------------------------------------------

cd /d "%~dp0"

set BUNDLE=tbh-helper.bundle

if not exist "%BUNDLE%" (
    echo [X] Cannot find %BUNDLE%
    pause
    exit /b 1
)

echo === Restoring git repository ===
echo.

if exist ".git" (
    echo Removing existing .git ...
    rmdir /s /q .git
)

git init -q
if errorlevel 1 (
    echo [X] git init failed. Is Git installed?
    echo     Download: https://git-scm.com/download/win
    pause
    exit /b 1
)

git fetch -q "%BUNDLE%" "refs/*:refs/*"

REM Files in the bundle have the same names as files already in this
REM folder, so checkout would refuse. Delete the duplicates first
REM (release\ and other untracked folders are NOT touched).
git ls-tree -r --name-only refs/heads/main > .git_bundle_files.txt
for /f "usebackq delims=" %%f in (.git_bundle_files.txt) do (
    if exist "%%f" del /q "%%f" 2>nul
)
del /q .git_bundle_files.txt 2>nul

git checkout -qf -B main refs/heads/main
if errorlevel 1 (
    echo [X] checkout failed
    pause
    exit /b 1
)

git tag -f v1.0.0 refs/tags/v1.0.0 2>nul

REM Set committer identity to avoid "Committer identity unknown"
git config user.name "TBH Helper"
git config user.email "noreply@github.com"

echo.
echo [OK] Restore complete
echo.
echo   Commits:
git log --oneline
echo.
echo   Tags:
git tag -l
echo.
echo   Next steps:
echo     1) Open https://github.com/new and create an EMPTY repo
echo        (do NOT tick Add a README / .gitignore / license)
echo     2) Open a terminal in this folder and run:
echo          git remote add origin https://github.com/YOUR_USER/REPO.git
echo          git push -u origin main
echo          git push origin v1.0.0
echo     3) Upload release\*.zip to the repo's Releases page
echo.
pause
