# -*- coding: utf-8 -*-
"""
一键发布：测试 → 打包 → 生成 zip → 提交 → 打标签 → 建 GitHub Release。

用法：
    python release.py                # 完整流程
    python release.py --dry-run      # 只做本地步骤，不推送
    python release.py --skip-tests   # 跳过测试
    python release.py --no-gh        # 不建 Release（只提交和打标签）

依赖：gh CLI（GitHub 官方命令行工具）
    winget install --id GitHub.cli
    gh auth login

如果没有 gh CLI，脚本会自动跳过建 Release 的步骤，
你可以在网页上手动上传 release/ 里的 zip。
"""

import argparse
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))

TESTS = ["core", "gui", "pixel", "worker", "scope", "nokeys", "page"]


def run(cmd, cwd=ROOT, check=True, capture=False):
    """执行命令。返回 (returncode, stdout)。"""
    printable = " ".join(cmd) if isinstance(cmd, list) else cmd
    if not capture:
        print("  $ %s" % printable)
    r = subprocess.run(cmd, cwd=cwd, shell=isinstance(cmd, str),
                       capture_output=capture, text=True)
    if check and r.returncode != 0:
        if capture:
            print(r.stdout or "")
            print(r.stderr or "")
        raise SystemExit("命令失败: %s" % printable)
    return r.returncode, (r.stdout if capture else "")


def step(n, title):
    print()
    print("=" * 60)
    print("  %d. %s" % (n, title))
    print("=" * 60)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true",
                    help="只做本地步骤，不 commit / push / release")
    ap.add_argument("--skip-tests", action="store_true", help="跳过测试")
    ap.add_argument("--no-gh", action="store_true", help="不建 GitHub Release")
    ap.add_argument("--version", help="版本号，默认读 VERSION 文件")
    args = ap.parse_args()

    # 读版本号
    vf = os.path.join(ROOT, "VERSION")
    version = args.version
    if not version:
        if os.path.exists(vf):
            with open(vf, encoding="utf-8") as f:
                version = f.read().strip()
        else:
            version = "1.0.0"

    # ---- 1. 测试 ----
    if not args.skip_tests:
        step(1, "跑测试")
        for t in TESTS:
            print("  tests/test_%s.py" % t)
            run([sys.executable, os.path.join("tests", "test_%s.py" % t)])
        print("  全部通过 ✓")

    # ---- 2. 打包 ----
    step(2, "打包 exe")
    run([sys.executable, "build.py", "--clean"])

    # ---- 3. 生成 zip ----
    step(3, "生成发布 zip")
    run([sys.executable, "make_release.py", "--version", version])
    release_dir = os.path.join(ROOT, "release")
    zips = [f for f in os.listdir(release_dir) if f.endswith(".zip")]
    if not zips:
        raise SystemExit("没有生成 zip")

    if args.dry_run:
        print()
        print("--dry-run：到此为止，不提交不推送。")
        print("产物在 release/：")
        for z in zips:
            print("  %s  (%.1f MB)"
                  % (z, os.path.getsize(os.path.join(release_dir, z)) / 1048576.0))
        return

    # ---- 4. 提交 ----
    step(4, "提交代码")
    run(["git", "add", "-A"])
    rc, out = run(["git", "status", "--short"], capture=True)
    if out.strip():
        print(out)
    run(["git", "commit", "-m", "release: v%s" % version])

    # ---- 5. 打标签 ----
    step(5, "打标签 v%s" % version)
    run(["git", "tag", "-a", "v%s" % version, "-m", "v%s" % version])

    # ---- 6. 推送 ----
    step(6, "推送到 GitHub")
    run(["git", "push", "origin", "main"])
    run(["git", "push", "origin", "v%s" % version])

    # ---- 7. 建 Release ----
    step(7, "创建 GitHub Release")
    if args.no_gh:
        print("  --no-gh：跳过。请手动到仓库页面创建 Release，")
        print("  上传 release/ 里的 zip。")
        return

    rc, _ = run(["gh", "--version"], check=False, capture=True)
    if rc != 0:
        print("  没装 gh CLI。请手动上传：")
        print("  https://github.com/<你的用户名>/<仓库名>/releases/new")
        for z in zips:
            print("    release/%s" % z)
        return

    notes = """挂机游戏背包自动清仓工具。

- 定时把背包装备转移到仓库，仓库满了自动翻页
- 全程只用鼠标，不发送任何键盘按键
- 找不到目标会跳过该步，等下个周期，不会乱点

解压即用，不需要安装 Python。
`config.json` 和 `run.log` 生成在 exe 同目录。
"""
    files = [os.path.join("release", z) for z in zips]
    run(["gh", "release", "create", "v%s" % version] + files +
        ["--title", "v%s" % version, "--notes", notes])

    print()
    print("完成 ✓")
    print("  https://github.com/<你的用户名>/<仓库名>/releases/tag/v%s" % version)


if __name__ == "__main__":
    main()
