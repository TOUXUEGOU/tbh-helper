@echo off
REM ---------------------------------------------------------------------------
REM 还原 git 仓库（从 tbh-helper.bundle）
REM
REM 双击本文件即可。还原后按提示关联 GitHub 远程仓库并推送。
REM ---------------------------------------------------------------------------

cd /d "%~dp0"

set BUNDLE=tbh-helper.bundle

if not exist "%BUNDLE%" (
    echo [X] 找不到 %BUNDLE%
    pause
    exit /b 1
)

echo === 还原 git 仓库 ===
echo.

if exist ".git" (
    echo 检测到已有 .git，先移除...
    rmdir /s /q .git
)

git init -q
if errorlevel 1 (
    echo [X] git init 失败 —— 是不是没装 Git？
    echo     下载：https://git-scm.com/download/win
    pause
    exit /b 1
)

git fetch -q "%BUNDLE%" "refs/*:refs/*"

REM bundle 里的文件和包根目录的文件同名，checkout 会被未跟踪文件挡住。
REM 先删掉 bundle 里追踪的同名副本（release\ 等未追踪目录不受影响），
REM 再用 -f 强制 checkout。
git ls-tree -r --name-only refs/heads/main > .git_bundle_files.txt
for /f "usebackq delims=" %%f in (.git_bundle_files.txt) do (
    if exist "%%f" del /q "%%f" 2>nul
)
del /q .git_bundle_files.txt 2>nul

git checkout -qf -B main refs/heads/main
if errorlevel 1 (
    echo [X] checkout 失败
    pause
    exit /b 1
)
git tag -f v1.0.0 refs/tags/v1.0.0 2>nul

REM 恢复提交身份，避免 Committer identity unknown
git config user.name "TBH Helper"
git config user.email "noreply@github.com"

echo.
echo [OK] 还原完成
echo.
echo   提交历史：
git log --oneline
echo.
echo   标签：
git tag -l
echo.
echo   下一步：
echo     1) 浏览器打开 https://github.com/new 创建一个空仓库
echo        （不要勾 Add a README / .gitignore / license）
echo     2) 在本目录打开命令行，执行：
echo          git remote add origin https://github.com/你的用户名/仓库名.git
echo          git push -u origin main
echo          git push origin v1.0.0
echo     3) 把 release\ 里的 zip 上传到仓库的 Releases 页面
echo.
pause
