# 上传到 GitHub —— 完整步骤

本文档假设你已经有（或即将注册）一个 GitHub 账号。

---

## 先理解一件事：exe 不进仓库，编译好的成品走 Releases

**为什么？**

| | 放仓库 | 放 Releases |
|---|---|---|
| 仓库体积 | 每加一个版本 +150MB | 0 |
| clone 速度 | 极慢（要下载所有历史版本） | 不受影响 |
| 版本管理 | 每个版本都是一次 commit | 每个版本一个附件，清晰独立 |
| GitHub 单文件限制 | **超过 100MB 直接拒绝 push** | 单个 Release 附件上限 2GB |

两个 exe 各 70MB+。哪怕塞进仓库，也会让 clone 变成噩梦。

**标准做法**：
- **GitHub 仓库** = 源码 + 文档（别人 clone 下来能自己 build）
- **GitHub Releases** = 编译好的 zip（别人直接下载就能用）

---

## 第一步：准备 git

```bash
cd <你的项目目录>/tbh-helper

git init
git add .
git status              # 确认要提交的文件 —— 重点看有没有 exe / 日志 / 配置
```

`.gitignore` 已经配好了，会自动排除 `dist/`、`build/`、`config.json`、`run.log`。
`git status` 里应该只看到源码、测试、模板图、文档。

**提交前重点确认这几项**：

```bash
git status --short
```

应该**看不到**（已被忽略）：
- `dist/` 里的两个 exe
- `config.json`（含你的窗口标题等本地设置）
- `run.log`（含运行记录）
- `diagnose.png`

应该**能看到**：
- 所有 `.py` 源码
- `presets/*.png`（5 张运行时模板图）
- `tests/`（含 fixtures 里的标定图）
- `README.md` / `LICENSE` / `.gitignore` / `requirements.txt` / `build.py`

---

## 第二步：第一次提交

```bash
git branch -M main
git commit -m "feat: TBH 自动清仓助手 v1.0.0

- 定时右键图1/图2、左键图5
- 备用图回退（图1/图2 找不到时用图3/图4）
- 仓库满了自动翻页（右下角格子饱和度判据）
- 全程不发键盘按键"
```

---

## 第三步：关联远程仓库

**先在 GitHub 网页上建一个空仓库**：

1. 打开 https://github.com/new
2. Repository name 填 `tbh-helper`（或你想要的名字）
3. **不要勾** "Add a README file" / "Add .gitignore" / "Choose a license"
   （本地已经有了，避免冲突）
4. 点 Create repository

然后在本地：

```bash
git remote add origin https://github.com/<你的用户名>/<仓库名>.git
git push -u origin main
```

> 推送时可能要求登录。GitHub 已不支持密码推送，需要用
> **Personal Access Token**：
> 1. GitHub 右上角头像 → Settings → Developer settings
> 2. Personal access tokens → Tokens (classic) → Generate new token
> 3. 勾选 `repo` 权限，设个有效期，生成后复制
> 4. 推送时用户名填 GitHub 用户名，密码位置粘贴这个 token

---

## 第四步：打标签（可选但推荐）

```bash
git tag -a v1.0.0 -m "第一个可用版本"
git push origin v1.0.0
```

---

## 第五步：把 exe 挂到 Releases

**方式 A：网页上传（最简单）**

1. 打开你的仓库页面 → 右侧 **Releases** → 点 **Create a new release**
2. **Choose a tag** → 选 `v1.0.0`（如果没有，先在 `Create a new tag` 里输入）
3. Release title 填 `v1.0.0`
4. Description 可以写：

```markdown
## TBH 自动清仓助手 v1.0.0

挂机游戏背包自动清仓工具。定时把背包装备转移到仓库，仓库满了自动翻页。

### 下载
- `TBH助手-v1.0.0.zip` —— 图形界面版，解压即用，不需要装 Python
- `TBH助手CLI.zip` —— 命令行版（可选，用于排查问题）

### 使用
1. 解压到任意目录（路径建议不含中文和空格）
2. 双击 `TBH助手.exe`
3. 选游戏窗口 → 勾「试运行」→ 点「立即执行一次」确认能识别
4. 取消勾选 → 点「▶ 开始运行」

### 说明
- 全程只用鼠标，不发送任何键盘按键
- 找不到目标会跳过该步，等下个周期，不会乱点
- `config.json` 和 `run.log` 生成在 exe 同目录
```

5. 把 zip 拖到上传区 → Publish release

**方式 B：命令行（gh CLI）**

```bash
gh release create v1.0.0 \
  "release/TBH助手-v1.0.0.zip" \
  "release/TBH助手CLI-v1.0.0.zip" \
  --title "v1.0.0" \
  --notes "挂机游戏背包自动清仓工具，仓库满了自动翻页"
```

---

## 以后再更新版本

```bash
# 改完代码，先测
python tests/test_core.py
python tests/test_gui.py
python tests/test_pixel.py
python tests/test_worker.py
python tests/test_scope.py
python tests/test_nokeys.py
python tests/test_page.py

# 打包
python build.py --clean

# 生成新的发布 zip（见下一节的脚本）
python make_release.py

# 提交并打标签
git add .
git commit -m "fix: 修正第 3 页翻页后的坐标换算"
git tag -a v1.0.1 -m "修正翻页坐标"
git push origin main --tags

# 上传 Release
gh release create v1.0.1 release/TBH助手-v1.0.1.zip --title "v1.0.1" --notes "..."
```

---

## 需要注意的几件事

### 1. 仓库可见性

- **Public（公开）**：任何人都能看到源码和你的游戏截图（`tests/fixtures/` 里那三张）
- **Private（私有）**：只有你自己能看到

标定图 `tests/fixtures/ref_empty.png` 等是**游戏画面截图**。虽然是空仓库/满仓库的界面，
不含账号信息，但如果你不想公开，删掉它们即可——`test_page.py` 会自动跳过相关断言。

### 2. GitHub 会不会误判为恶意软件？

单文件 exe + 屏幕截图 + 鼠标模拟，是自动化工具的常见特征，
GitHub 的扫描**偶尔**会误报。真的遇到的话：

- 上传 Release 附件（不走 git push）一般不会被拦
- 如果被拦，在仓库里加一个 `.github/workflows/release.yml`，
  用 Actions 自动构建并上传 Release
- 或者在 README 里说明用途，提交 appeal

### 3. 不要把 exe 提交进 git

已经用 `.gitignore` 挡住了。如果不小心提交了：

```bash
git rm --cached dist/TBH助手.exe
git commit -m "chore: 从版本控制移除 exe"
```

注意：**这只能移除后续提交，已经进历史的部分还在**。
如果历史里已经有大文件，用 `git filter-repo` 清理（比 filter-branch 快很多）：

```bash
pip install git-filter-repo
git filter-repo --path dist/ --invert-paths --force
git push --force origin main
```

### 4. 版本号别用中文

Release 的 tag 用 `v1.0.0` 这种格式，方便以后自动化更新。

### 5. Windows Defender 的误报

PyInstaller 打的单文件 exe 常被杀软误报（因为它会自我解压到临时目录）。
如果别人下载后报毒，可以：

- 在 Release 说明里加一句「PyInstaller 打包的单文件 exe 可能触发误报，
  源码可用 `python build.py` 自行构建」
- 或者改用 `--onedir` 模式（打成一个文件夹而非单文件，误报率低很多）：

```bash
python build.py --onedir
```

---

## 一键上传脚本

如果你想更省事，可以用 `gh` CLI 一步到位：

```bash
# 首次使用
gh auth login

# 一键：测试 → 打包 → 提交 → 打标签 → 建 Release
python release.py
```

详见 `release.py` 的说明。
