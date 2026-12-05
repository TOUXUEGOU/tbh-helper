#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# 还原 git 仓库（从 tbh-helper.bundle）
#
# 用法（Windows Git Bash / Linux / macOS）：
#   ./恢复git仓库.sh
#
# Windows 用户可以直接双击 恢复git仓库.bat
# ---------------------------------------------------------------------------

cd "$(dirname "$0")" || exit 1

BUNDLE="tbh-helper.bundle"

if [ ! -f "$BUNDLE" ]; then
    echo "[X] 找不到 $BUNDLE"
    exit 1
fi

echo "=== 还原 git 仓库 ==="
echo

# 已有 .git 就先清掉，避免冲突
if [ -d ".git" ]; then
    echo "移除已有的 .git ..."
    rm -rf .git
fi

git init -q || { echo "[X] git init 失败 —— 是不是没装 Git？"; exit 1; }
git fetch -q "$BUNDLE" 'refs/*:refs/*' || { echo "[X] fetch 失败"; exit 1; }

# bundle 里的文件和包根目录的文件同名，checkout 会被未跟踪文件挡住。
# 做法：把 bundle 里追踪的文件名列出来，删掉这些未跟踪副本，再 checkout。
# 注意 release/ 等未追踪目录不在列表里，不会被删。
git ls-tree -r --name-only refs/heads/main > .git_bundle_files.txt
while IFS= read -r f; do
    if [ -f "$f" ] && ! git ls-files --error-unmatch "$f" >/dev/null 2>&1; then
        rm -f "$f"
    fi
done < .git_bundle_files.txt
rm -f .git_bundle_files.txt

# -f 强制覆盖残留的冲突文件（内容来自 bundle，一定是权威版本）
git checkout -qf -B main refs/heads/main || { echo "[X] checkout 失败"; exit 1; }
git tag -f v1.0.0 refs/tags/v1.0.0 2>/dev/null

# 恢复提交身份，避免 "Committer identity unknown"
git config user.name "TBH Helper"
git config user.email "noreply@github.com"

echo
echo "[OK] 还原完成"
echo
echo "  提交历史："
git log --oneline | sed 's/^/    /'
echo
echo "  标签："
git tag -l | sed 's/^/    /'
echo
echo "  下一步："
echo "    1) 浏览器打开 https://github.com/new 创建一个空仓库"
echo "       （不要勾 Add a README / .gitignore / license）"
echo "    2) 在本目录打开命令行，执行："
echo "         git remote add origin https://github.com/你的用户名/仓库名.git"
echo "         git push -u origin main"
echo "         git push origin v1.0.0"
echo "    3) 把 release/ 里的 zip 上传到仓库的 Releases 页面"
echo
