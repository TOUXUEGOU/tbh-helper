# -*- coding: utf-8 -*-
"""
打包「带到另一台电脑上上传 GitHub」的完整迁移包。

包含：
  · 全部源码
  · .git 目录（带提交历史和 v1.0.0 标签，可直接 git push）
  · dist/ 已编译的 exe
  · release/ 已打好的发布 zip
  · 上传步骤-新电脑.md

用法：
    python make_portable.py
    python make_portable.py --out D:/somewhere
"""

import argparse
import os
import shutil
import subprocess
import zipfile

ROOT = os.path.dirname(os.path.abspath(__file__))
PKG_DIR = os.path.join(ROOT, "package")

# 要带进包里的东西
#
# 注意：不要把 .git/ 目录塞进 zip ——
#   Windows 资源管理器 / 部分解压工具会跳过以点开头的目录，
#   结果就是 .git 丢失、git 仓库损坏（实测踩过）。
#   改用 git bundle：单个文件，跨平台可靠，还原后历史和标签完整。
INCLUDE_DIRS = [
    "presets",       # 运行时模板图
    "tests",         # 测试
    "release",       # 打好的发布 zip（已含 exe，不用再带 dist/）
]

INCLUDE_FILES = [
    "engine.py",
    "tbh_helper.py",
    "run_cli.py",
    "vision.py",
    "winapi.py",
    "diagnose.py",
    "build.py",
    "make_release.py",
    "release.py",
    "make_portable.py",
    "恢复git仓库.sh",        # 还原脚本（Linux/macOS/Git Bash）
    "恢复git仓库.bat",       # 还原脚本（Windows 双击）
    "恢复git仓库.sh",        # 还原脚本（Linux/macOS/Git Bash）
    "restore-git.bat",      # 英文名副本（避免中文文件名编码问题）
    "restore-git.sh",       # 英文名副本
    "README.md",
    "GITHUB_GUIDE.md",
    "上传步骤-新电脑.md",
    "LICENSE",
    "requirements.txt",
    "VERSION",
    ".gitignore",
]

# 排除的东西
EXCLUDE_NAMES = {
    "__pycache__", ".pytest_cache", ".idea", ".vscode",
    "config.json", "run.log", "diagnose.png",
}
EXCLUDE_SUFFIX = (".pyc", ".pyo", ".log")


def should_skip(name):
    if name in EXCLUDE_NAMES:
        return True
    return name.endswith(EXCLUDE_SUFFIX)


def make_bundle():
    """生成 git bundle（git 历史的备份）。

    不入库（.gitignore 已忽略），每次打包时重新生成，
    避免 bundle 内容自包含导致无限膨胀。

    关键：bundle 必须包含**所有**工作区改动，否则还原时会和
    包根目录的文件冲突（checkout 被未跟踪文件挡住）。
    所以先检查工作区是否干净，不干净就报错提示先提交。
    """
    r = subprocess.run(["git", "status", "--porcelain"],
                       cwd=ROOT, capture_output=True, text=True)
    dirty = [l for l in r.stdout.splitlines()
             if l.strip() and not l.startswith("??")]
    if dirty:
        print()
        print("✗ 工作区有未提交的改动，bundle 会和包里的文件冲突。")
        print("  请先提交：git add -A && git commit -m \"...\"")
        print()
        for l in dirty[:10]:
            print("    " + l)
        raise SystemExit(1)

    bundle = os.path.join(ROOT, "tbh-helper.bundle")
    if os.path.exists(bundle):
        os.remove(bundle)
    r = subprocess.run(
        ["git", "bundle", "create", bundle, "--all"],
        cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit("生成 bundle 失败: %s" % (r.stderr or r.stdout))
    return bundle


def add_tree(zf, root, arc_prefix):
    """把一个目录递归加进 zip。"""
    count = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if not should_skip(d)]
        rel = os.path.relpath(dirpath, root)
        arc_dir = arc_prefix if rel == "." else "%s/%s" % (arc_prefix, rel.replace("\\", "/"))
        for fn in filenames:
            if should_skip(fn):
                continue
            full = os.path.join(dirpath, fn)
            arc = "%s/%s" % (arc_dir, fn)
            zf.write(full, arc)
            count += 1
    return count


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=ROOT, help="输出目录")
    args = ap.parse_args()

    out_dir = os.path.abspath(args.out)
    os.makedirs(out_dir, exist_ok=True)

    pkg_name = "tbh-helper-上传包-v1.0.0"
    out_zip = os.path.join(out_dir, pkg_name + ".zip")

    if os.path.exists(out_zip):
        os.remove(out_zip)

    total = 0
    print("打包 %s" % pkg_name)

    # 先生成 git bundle（git 历史的备份）
    bundle = make_bundle()
    print("  生成 git bundle: %s (%.0f KB)"
          % (os.path.basename(bundle), os.path.getsize(bundle) / 1024.0))
    with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        # 目录
        for d in INCLUDE_DIRS:
            src = os.path.join(ROOT, d)
            if not os.path.isdir(src):
                print("  ! 跳过（不存在）: %s" % d)
                continue
            n = add_tree(zf, src, "tbh-helper/%s" % d)
            total += n
            print("  + %-12s %d 个文件" % (d + "/", n))
        # 单文件（bundle 单独加，因为它不在 INCLUDE_FILES 里）
        for f in INCLUDE_FILES + ["tbh-helper.bundle"]:
            src = os.path.join(ROOT, f)
            if not os.path.exists(src):
                print("  ! 跳过（不存在）: %s" % f)
                continue
            zf.write(src, "tbh-helper/%s" % f)
            total += 1
        print("  + %-12s %d 个文件" % ("根目录", len(INCLUDE_FILES)))

    size = os.path.getsize(out_zip) / 1048576.0
    print()
    print("共 %d 个文件" % total)
    print("输出: %s  (%.1f MB)" % (out_zip, size))

    # 校验
    with zipfile.ZipFile(out_zip) as zf:
        names = zf.namelist()
        must = [
            "tbh-helper/tbh-helper.bundle",
            "tbh-helper/engine.py",
            "tbh-helper/README.md",
            "tbh-helper/上传步骤-新电脑.md",
            "tbh-helper/恢复git仓库.bat",
            "tbh-helper/恢复git仓库.sh",
            "tbh-helper/restore-git.bat",
            "tbh-helper/restore-git.sh",
        ]
        missing = [m for m in must if m not in names]
        if missing:
            print()
            print("✗ 缺少关键文件:")
            for m in missing:
                print("    " + m)
            raise SystemExit(1)
        zips = [n for n in names if n.endswith(".zip") and "/release/" in n]
        print()
        print("✓ 校验通过")
        print("  git 历史: tbh-helper.bundle（用「恢复git仓库.bat」还原）")
        print("  发布 zip: %d 个" % len(zips))
        for z in zips:
            print("    " + z)
        # 确认没混进 .git 目录（会被解压工具跳过）
        has_git_dir = any("/.git/" in n for n in names)
        print("  .git 目录: %s" % ("⚠ 混入了（应只用 bundle）" if has_git_dir
                                   else "未混入 ✓"))


if __name__ == "__main__":
    main()
