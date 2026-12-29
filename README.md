<div align="center">

<img src="assets/app_icon.png" alt="灵魂喵伴图标" width="112" />

# 灵魂喵伴（OffWork Cat）

**原生 Win32 透明桌面猫咪伴侣 &amp; 下班倒计时小助手**

零彩边分层透明 · 不抢键盘焦点 · 活动窗口顶部停靠 · 轻游戏化治愈陪伴

![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20macOS-0078D6?style=flat-square)
![Python](https://img.shields.io/badge/Python-3.6.5%2B-3776AB?style=flat-square&logo=python&logoColor=white)
![Release](https://img.shields.io/badge/Release-v1.0.0-orange?style=flat-square)
![Dependency](https://img.shields.io/badge/Pillow-%3E%3D8.2.0-8CA1AF?style=flat-square)
![License](https://img.shields.io/badge/License-MIT-green?style=flat-square)

<br />

[下载 Windows 免安装版](https://github.com/hzmhello/offwork-cat/releases/download/v1.0.0/OffWorkCat-v1.0.0-win-x64.exe) · [下载 macOS 安装包](https://github.com/hzmhello/offwork-cat/releases/download/v1.0.0/OffWorkCat-v1.0.0-macOS-x86_64.dmg) · [小白使用说明书](docs/USER_GUIDE.md) · [功能亮点](#核心功能亮点)

</div>

---

## 实际桌面效果

<div align="center">
  <img src="docs/screenshot.png" alt="灵魂喵伴实际桌面运行截图（奶油主题 + 完整倒计时卡片）" width="240" />
  <br />
  <sub>奶油主题（<code>cream</code>）+ 完整倒计时卡片（<code>full</code>）：透明无白边贴合桌面壁纸，实时显示距下班时间、亲密度等级与时段关怀语录。</sub>
</div>

---

## 猫咪图鉴与姿态预览

内置 **4 个猫咪品种**、**13 种日常姿态**（其中 `sit` / `loaf` / `sleep` / `play` / `eat` 为 **4 帧流畅动画**，`litter` 为双帧动画），所有精灵图均已归一化为 `176×176` 透明底 PNG：

| 品种 | 乖乖坐好 (`sit`) | 揣手趴着 (`loaf`) | 蜷着睡觉 (`sleep`) | 玩毛线球 (`play`) | 钓小鱼干 (`fishing`) | 吃猫粮 (`eat`) |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **奶牛猫** `cow` | <img src="assets/breeds/cow/sit.png" width="76" alt="奶牛猫坐姿" /> | <img src="assets/breeds/cow/loaf.png" width="76" alt="奶牛猫揣手" /> | <img src="assets/breeds/cow/sleep.png" width="76" alt="奶牛猫睡觉" /> | <img src="assets/breeds/cow/play.png" width="76" alt="奶牛猫玩耍" /> | <img src="assets/breeds/cow/fishing.png" width="76" alt="奶牛猫钓鱼" /> | <img src="assets/breeds/cow/eat.png" width="76" alt="奶牛猫吃粮" /> |
| **橘猫** `orange` | <img src="assets/breeds/orange/sit.png" width="76" alt="橘猫坐姿" /> | <img src="assets/breeds/orange/loaf.png" width="76" alt="橘猫揣手" /> | <img src="assets/breeds/orange/sleep.png" width="76" alt="橘猫睡觉" /> | <img src="assets/breeds/orange/play.png" width="76" alt="橘猫玩耍" /> | <img src="assets/breeds/orange/fishing.png" width="76" alt="橘猫钓鱼" /> | <img src="assets/breeds/orange/eat.png" width="76" alt="橘猫吃粮" /> |
| **狸花猫** `tabby` | <img src="assets/breeds/tabby/sit.png" width="76" alt="狸花猫坐姿" /> | <img src="assets/breeds/tabby/loaf.png" width="76" alt="狸花猫揣手" /> | <img src="assets/breeds/tabby/sleep.png" width="76" alt="狸花猫睡觉" /> | <img src="assets/breeds/tabby/play.png" width="76" alt="狸花猫玩耍" /> | <img src="assets/breeds/tabby/fishing.png" width="76" alt="狸花猫钓鱼" /> | <img src="assets/breeds/tabby/eat.png" width="76" alt="狸花猫吃粮" /> |
| **三花猫** `calico` | <img src="assets/breeds/calico/sit.png" width="76" alt="三花猫坐姿" /> | <img src="assets/breeds/calico/loaf.png" width="76" alt="三花猫揣手" /> | <img src="assets/breeds/calico/sleep.png" width="76" alt="三花猫睡觉" /> | <img src="assets/breeds/calico/play.png" width="76" alt="三花猫玩耍" /> | <img src="assets/breeds/calico/fishing.png" width="76" alt="三花猫钓鱼" /> | <img src="assets/breeds/calico/eat.png" width="76" alt="三花猫吃粮" /> |

> 其余姿态：`lie`（懒洋洋躺着）、`peek`（趴窗边偷看）、`stretch`（伸懒腰）、`groom`（舔毛洗脸）、`curious`（歪头好奇）、`litter`（猫砂盆埋砂）、`knead`（踩奶）。

---

## 核心功能亮点

### 1. 下班倒计时与打卡管理
- **精准时段感知**：支持自定义上下班时间（含跨午夜夜班），自动识别上班前、工作早/中/临近下班、午休、下午茶、下班、加班及周末/节假日。
- **打卡与加班记录**：一键「打卡下班」、支持撤销当日打卡、内置历史打卡与加班时长查看窗口，并支持导出 **CSV**。
- **多节点提醒**：默认在下班前 `30 / 15 / 5` 分钟及准点弹窗气泡提醒，支持配置加班关怀间隔。

### 2. 原生 Win32 渲染与窗口体验
- **真·透明无白边**：基于 `WS_EX_LAYERED` + Per-Pixel Alpha DIB 渲染与 2x 超采样，零彩边锯齿。
- **不抢焦点**：采用 `WS_EX_NOACTIVATE`，点击、摸猫、逗猫均不打断你的编码或文档输入。
- **窗口顶部自动停靠**：可自动趴在当前活动窗口（浮窗或最大化窗口）上边缘，支持 Per-Monitor DPI Awareness v2 与全屏自动隐藏。
- **3 套视觉主题 × 3 种卡片模式**：
  - 主题：`cream`（奶油暖色）/ `dark`（深夜暗色）/ `matcha`（清新抹茶）
  - 卡片：`full`（完整倒计时卡）/ `mini`（迷你胶囊）/ `hidden`（纯猫咪极简模式）

### 3. 双猫剧场与桌面互动玩具
- **可选伙伴猫**：一键开启第二只猫咪同框互动，主猫与伙伴猫品种可自由组合（支持 `auto` 自动搭配）。
- **抚摸与呼噜暴击**：点击或鼠标连续揉搓猫咪积累呼噜值，触发害羞脸红、爱心粒子与暴击奖励。
- **3 种互动玩具/小游戏**：
  - **激光笔逗猫**：猫咪追着光点跑动扑抓
  - **羽毛逗猫棒**：左键甩动，累计扑中次数解锁徽章
  - **20 秒接小鱼干小游戏**：移动鼠标接鱼并叠加连击（Combo），结束后按得分与连击发放鱼干币
- **悬停快捷图标栏**：鼠标悬停在猫咪上方淡入快捷按钮，常用操作一键直达（可关闭）。
- **小猫互动问答**：工作间隙随机弹出治愈互动选项，回应可提升亲密度与解锁徽章。

### 4. 轻游戏化养成系统（零焦虑设计）
- **无焦虑状态衰减**：饱食度、心情、精力均设有软下限与离线衰减上限，忙碌几天回来猫咪依然元气满满。
- **零食商店（4 种）**：经典小鱼干、魔法猫条、鸡肉冻干、快乐猫薄荷（触发 7 秒彩虹嗨翻彩蛋）。
- **穿搭与猫窝（10 件配饰 + 6 款坐垫）**：6 款头饰（红蝴蝶结、幸运四叶草、酷黑墨镜、飞行护目镜、小恶魔角、小金皇冠）、4 款颈饰（红绳金铃铛、青柠领结、格纹围巾、招财金币）与 6 款猫窝坐垫（含程序员键盘垫、星月云朵窝等）。
- **出门寻宝图鉴（20 件）**：涵盖 `N`（10）/ `R`（6）/ `SR`（4）三档稀有度（失踪的 Ctrl 键帽、一次编过护身符、零 Bug 奇迹徽章等）。
- **成长与收集**：6 档亲密度等级、4 个成长阶段（幼猫实习生 → 元气工位猫 → 摸鱼大管家 → 灵魂猫神）、5 种性格倾向与天赋表演、12 枚成就徽章、每日 3 项任务、每日签运及 1/3/7/14/30 天陪伴里程碑礼包。

### 5. 专注番茄钟与健康护航
- **番茄钟**：可自定义专注时长、短休、长休及长休周期，支持暂停/继续/跳过休息。
- **健康提醒**：独立开关**喝水 / 护眼 / 活动 / 拉伸**提醒。
- **免打扰模式**：支持手动免打扰、定时免打扰时段、番茄钟专注期间自动静默、屏幕共享自动静默。
- **开机自启**：写入当前用户注册表 `Run` 项，无需管理员权限即可一键开关。

### 6. 自定义人格与台词包
- 在 `custom/personas/<id>/` 下编辑 `persona.json` 与 `phrases.json`，即可定制猫咪昵称、主人称呼、口癖、语气、作息与分场景台词。
- 内置 20 句洗牌袋去重机制（整轮无重复且跨轮不连句），支持热重载与「配置体检」。
- 附带可直接启用的示例人格包：[custom/personas/my-cat/](custom/personas/my-cat/)。

---

## 日常操作一览

| 操作 | 效果 |
| :--- | :--- |
| **左键单击猫咪** | 抚摸互动、随机治愈台词与表情反馈 |
| **鼠标在猫咪身上来回揉搓** | 积攒呼噜槽，触发呼噜大爆发 |
| **左键按住拖动** | 自由摆放猫咪位置（自动切换为自由摆放模式） |
| **鼠标悬停猫咪上方** | 淡入悬停快捷图标栏 |
| **右键点击猫咪** | 打开完整菜单（打卡/记录、换猫猫、换姿态、主题、卡片模式、猫窝商店、玩具/小游戏、番茄钟、健康提醒、免打扰、猫咪与语句、设置、开机自启） |
| **玩具/小游戏模式中点 `×` 或右键** | 退出激光笔 / 羽毛棒 / 接小鱼干模式 |

---

## 3 步快速下载使用（小白必看）

**不用装 Python，不用敲复杂命令，下载就能养猫：**

| 你的电脑 | 点这里下载 | 怎么打开 |
| :--- | :--- | :--- |
| **Windows 10 / 11（64 位）** | [OffWorkCat-v1.0.0-win-x64.exe](https://github.com/hzmhello/offwork-cat/releases/download/v1.0.0/OffWorkCat-v1.0.0-win-x64.exe)（32.8 MB） | 放到桌面或普通文件夹（**别放 `C:\Program Files\`**），直接双击；如弹 SmartScreen 点「更多信息 → 仍要运行」 |
| **苹果 Mac（Intel / M1–M4）** | [OffWorkCat-v1.0.0-macOS-x86_64.dmg](https://github.com/hzmhello/offwork-cat/releases/download/v1.0.0/OffWorkCat-v1.0.0-macOS-x86_64.dmg)（24.4 MB） | 拖进「应用程序」；首次如提示无法验证，终端执行 `xattr -cr /Applications/OffWorkCat.app` 后打开 |
| Mac 备用压缩包 | [OffWorkCat-v1.0.0-macOS-x86_64.zip](https://github.com/hzmhello/offwork-cat/releases/download/v1.0.0/OffWorkCat-v1.0.0-macOS-x86_64.zip)（21.6 MB） | 解压得到 `OffWorkCat.app`（[SHA-256 校验](https://github.com/hzmhello/offwork-cat/releases/download/v1.0.0/SHA256SUMS-macOS.txt)） |

> **30 秒上手**：打开软件 → **右键小猫** → 「上下班与设置…」填好时间 → 按**鼠标中键（滚轮）**呼出倒计时卡片 → 点悬停的**小屋图标**领新手礼。  
> **完整图文说明书**（手势、13 姿态图鉴、小游戏、喵星小屋、进阶配置与排错）：**[docs/USER_GUIDE.md](docs/USER_GUIDE.md)**

---

## 平台兼容性说明

| 平台 | 支持状态 | 说明 |
| :--- | :---: | :--- |
| **Windows 10 / 11（64 位）** | ✅ 已实测 | 下载 `OffWorkCat-v1.0.0-win-x64.exe` 即开即用（实测于 Win11 24H2 x64） |
| **Windows 7** | ❌ 不支持（EXE） | `v1.0.0` EXE 由 Python 3.10 + PyInstaller 5.13 打包，Python 3.9+ 已停止支持 Win7；源码保留 Python 3.6.5+ 兼容，如需 Win7 请使用 Python 3.8 自行打包 |
| **32 位 Windows** | ❌ 不支持（EXE） | 预编译包为 `x64` 架构，32 位系统无法启动 |
| **Windows 8 / 8.1 / ARM64** | ⚠️ 待实测 | 理论兼容（ARM64 支持 x64 模拟；DPI API 已有旧版回退），未经实机验证 |
| **macOS 12+（Intel / Apple Silicon）** | ✅ 云端实测通过 | 提供 [`OffWorkCat-v1.0.0-macOS-x86_64.dmg`](https://github.com/hzmhello/offwork-cat/releases/download/v1.0.0/OffWorkCat-v1.0.0-macOS-x86_64.dmg)（Intel 原生；Apple Silicon 通过 Rosetta 2 运行，亦支持源码原生 `arm64` 运行）。已在 GitHub Actions `macOS 15.8.3` 通过全量自检、GUI 冒烟与签名校验，详见 [`macos/README.md`](macos/README.md) |

### Windows 部署注意事项
- **存放路径**：请放在有写权限的目录（如桌面或个人文件夹），**不要放在 `C:\Program Files\` 等只读目录**，否则无法保存 JSON 存档。
- **中文字体**：主程序默认加载微软雅黑（`msyh.ttc` / `msyhbd.ttc`）或黑体（`simhei.ttf`）；英文/精简版 Windows 若缺中文字体，需安装中文语言包。
- **未签名提示**：EXE 未做商业代码签名，若触发 Windows SmartScreen，点击「更多信息 → 仍要运行」即可。

---

## 快速开始

### Windows：直接下载 EXE（免安装 Python，推荐）

前往 [Releases v1.0.0](https://github.com/hzmhello/offwork-cat/releases/tag/v1.0.0) 下载 `OffWorkCat-v1.0.0-win-x64.exe`（Windows 64 位），放到任意可写文件夹后双击即可运行。

> 首次运行会在 exe 同目录自动生成 `offwork_cat_config.json`、`offwork_cat_life.json`、`offwork_cat_records.json` 保存你的设置与存档。

### macOS：原生桌面包（独立 `macos/` 目录）

- **DMG 安装包**（拖入 `Applications`）：[OffWorkCat-v1.0.0-macOS-x86_64.dmg](https://github.com/hzmhello/offwork-cat/releases/download/v1.0.0/OffWorkCat-v1.0.0-macOS-x86_64.dmg)（24.44 MB）
- **ZIP 免安装压缩包**：[OffWorkCat-v1.0.0-macOS-x86_64.zip](https://github.com/hzmhello/offwork-cat/releases/download/v1.0.0/OffWorkCat-v1.0.0-macOS-x86_64.zip)（21.56 MB）
- **SHA-256 校验文件**：[SHA256SUMS-macOS.txt](https://github.com/hzmhello/offwork-cat/releases/download/v1.0.0/SHA256SUMS-macOS.txt)

完整安装、首次打开 Gatekeeper 放行（`xattr -cr /Applications/OffWorkCat.app`）、菜单栏图标与权限说明见 [macos/README.md](macos/README.md)。

### 从源码运行（Windows）

#### 环境要求
- **操作系统**：Windows（依赖 Win32 API、`ctypes`、`winreg` 与 `tkinter` 对话框）
- **Python**：`3.6.5` 及以上（已在 `Python 3.10.10` 下完成验证）
- **依赖包**：`Pillow>=8.2.0`

#### 安装与运行

```powershell
# 1. 克隆仓库（或下载 ZIP 解压）
git clone https://github.com/hzmhello/offwork-cat.git
cd offwork-cat

# 2. 安装运行依赖
python -m pip install -r requirements.txt

# 3. 启动（也可直接双击 run_offwork_cat.bat 无黑窗启动）
python offwork_cat.py
```

#### 可选启动参数

```powershell
# 运行内置自检（字体/字形、零重叠、边界、玩具退出、20 句洗牌袋、3x3 主题渲染）
python offwork_cat.py --test

# 安全模式：忽略 custom/ 自定义人格包，强制使用内置默认配置与台词
python offwork_cat.py --safe

# 临时启用指定人格包（例如内置示例 my-cat）
python offwork_cat.py --persona my-cat
```

首次运行后，程序会在自身所在目录自动创建个人存档文件（均已列入 `.gitignore`）：
- `offwork_cat_config.json`：窗口位置、上下班时间、主题、亲密度与偏好设置
- `offwork_cat_life.json`：鱼干币、零食背包、配饰、猫窝、寻宝图鉴、徽章与日记
- `offwork_cat_records.json`：每日打卡与加班记录

---

## 打包为独立 EXE（可选）

使用自带的 [offwork_cat.spec](offwork_cat.spec) 可打包为单文件 Windows 可执行程序（自动排除 `assets/_backup_*`）：

```powershell
python -m pip install pyinstaller
pyinstaller offwork_cat.spec
```

生成的 `dist/灵魂喵伴.exe` 可单独放置运行，会在 exe 同目录读写上述 JSON 存档文件。

---

## 目录结构

```text
offwork-cat/
├── offwork_cat.py              # 主程序（Win32 透明窗口、渲染、倒计时、交互与自检）
├── offwork_cat_custom.py       # 人格、台词与姿态自定义引擎（纯标准库）
├── offwork_cat_life.py         # 商店、配饰、猫窝、寻宝、徽章、任务与小游戏引擎
├── offwork_cat.spec            # PyInstaller 打包配置
├── run_offwork_cat.bat         # Windows 无黑窗启动脚本
├── requirements.txt            # Python 依赖声明
├── LICENSE                     # MIT 开源协议
├── assets/
│   ├── app_icon.ico / .png     # 应用图标
│   ├── cat_main*.png           # 主猫兜底素材（自检引用）
│   ├── cat_partner*.png        # 伙伴猫兜底素材（自检引用）
│   └── breeds/                 # 4 品种标准化透明精灵图（176×176 RGBA）
│       ├── cow/
│       ├── orange/
│       ├── tabby/
│       └── calico/
├── custom/
│   └── personas/
│       └── my-cat/             # 自定义人格与台词示例
├── docs/
│   ├── USER_GUIDE.md           # 小白完整使用说明书（Windows + macOS）
│   └── screenshot.png          # README 桌面运行截图
├── macos/
│   ├── offwork_cat_mac.py      # macOS 原生 AppKit/Quartz 入口（复用核心引擎）
│   ├── build_mac_app.py        # macOS .app / .dmg / .zip 自动打包脚本
│   ├── requirements-mac.txt    # macOS 专属依赖（PyObjC）
│   ├── run_mac.sh              # macOS 启动脚本
│   └── README.md               # macOS 下载、部署与权限说明
├── .github/workflows/
│   └── build-macos.yml         # macOS 云端自动测试、打包与 Release 上传工作流
└── tools/
    └── process_cat_assets.py   # 可选素材批处理管线（去白边、绿幕抠图、4 帧切分、归一化）
```

## 素材处理工具（可选）

[tools/process_cat_assets.py](tools/process_cat_assets.py) 用于重新处理原始精灵图与水平 4 帧精灵表，需要额外安装 `numpy`：

```powershell
python -m pip install numpy
python tools/process_cat_assets.py
```

脚本按相对路径读写（无需修改绝对路径）：
- `tools/backup_breeds/<breed>/*.png`：原始待处理图片
- `tools/raw_sheets/`（可选）：`<breed>_<pose>_sheet*.{jpg,png}` 水平 4 帧表
- `tools/contact_sheets/`：输出的浅色/深色背景 QA 总览图

---

## 开源协议

本项目基于 [MIT License](LICENSE) 开源。
