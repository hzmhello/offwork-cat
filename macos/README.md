# 灵魂喵伴（OffWork Cat）— macOS 原生版

基于 **PyObjC + AppKit + Quartz** 构建的 macOS 原生桌面猫咪伴侣，完整复用主仓库的核心引擎（`offwork_cat.py`、`offwork_cat_custom.py`、`offwork_cat_life.py`）与 4 品种 13 姿态全部素材。

## 核心特性

- **原生无边框透明 `NSPanel`**：逐像素透明、不抢键盘焦点、跨桌面 Space 悬浮（无 Dock 图标打扰）
- **macOS 顶部菜单栏图标（`NSStatusItem`）**：即使猫咪被隐藏或拖出屏幕，随时可从菜单栏呼出、切换主题或重置位置
- **完整功能复用**：下班倒计时、跨午夜班次、打卡/加班 CSV 导出、4 品种 × 13 姿态、3 套主题 × 3 种卡片模式、双猫剧场、呼噜暴击、激光笔/羽毛棒/20 秒接小鱼干、番茄钟、健康提醒、喵星小屋与自定义人格
- **原生 AppKit 弹窗**：设置 / 记录 / 小屋 / 人格管理均为原生 `NSAlert`，无 Tcl/Tk 冲突
- **权限优雅降级**：窗口顶部自动停靠与空闲检测基于 `Quartz`，未授权限时自动退化为自由摆放，绝不崩溃
- **规范数据目录**：打包版存档位于 `~/Library/Application Support/OffWorkCat/`，不写入只读 `.app` 包内部

## 下载与部署

### 方式一：直接下载 `.dmg` / `.zip`（推荐）

从 [GitHub Releases v1.0.0](https://github.com/hzmhello/offwork-cat/releases/tag/v1.0.0) 直接下载：

- **DMG 安装包**：[OffWorkCat-v1.0.0-macOS-x86_64.dmg](https://github.com/hzmhello/offwork-cat/releases/download/v1.0.0/OffWorkCat-v1.0.0-macOS-x86_64.dmg)（24.44 MB，拖入 `Applications` 即可）
- **ZIP 压缩包**：[OffWorkCat-v1.0.0-macOS-x86_64.zip](https://github.com/hzmhello/offwork-cat/releases/download/v1.0.0/OffWorkCat-v1.0.0-macOS-x86_64.zip)（21.56 MB，解压得到 `OffWorkCat.app`）
- **校验文件**：[SHA256SUMS-macOS.txt](https://github.com/hzmhello/offwork-cat/releases/download/v1.0.0/SHA256SUMS-macOS.txt)

> 架构说明：`x86_64` 预编译包可在 **Intel Mac 原生运行**，也可在 **Apple Silicon（M1/M2/M3/M4）Mac 上通过 Rosetta 2 运行**。若希望 Apple Silicon 原生 `arm64` 运行，推荐使用下方「方式二：从源码运行」或在本机执行 `python3 macos/build_mac_app.py`。

#### 首次打开提示「已损坏」或「无法验证开发者」处理方法

本开源版本采用 **ad-hoc 自签名**（未购买 Apple Developer 年费证书公证），macOS Gatekeeper 首次打开时会拦截。安装到「应用程序」后，在终端执行一次即可：

```bash
xattr -cr /Applications/OffWorkCat.app
open /Applications/OffWorkCat.app
```

> 或在访达中**右键点击 `OffWorkCat.app` → 打开 → 仍要打开**。

### 方式二：从源码运行（兼容 Apple Silicon & Intel Mac）

```bash
git clone https://github.com/hzmhello/offwork-cat.git
cd offwork-cat

python3 -m pip install -r macos/requirements-mac.txt
python3 macos/offwork_cat_mac.py
```

#### 验证与启动参数

```bash
# 运行核心 + macOS 平台自检（字体、坐标换算、plist、AppKit NSImage、Quartz）
python3 macos/offwork_cat_mac.py --test

# 安全模式（忽略 custom/ 自定义人格）
python3 macos/offwork_cat_mac.py --safe

# 指定人格包
python3 macos/offwork_cat_mac.py --persona my-cat
```

## 系统要求与已知限制

- **系统版本**：macOS 12.0 Monterey 及以上（`v1.0.0` 预编译包为 `x86_64`，Apple Silicon 经 Rosetta 2 运行或源码原生 `arm64` 运行）
- **可选权限**：如需自动停靠在其他软件窗口顶部，可在「系统设置 → 隐私与安全性 → 屏幕录制 / 辅助功能」中按需授权
- **开机自启**：通过 `~/Library/LaunchAgents/com.hzmhello.offworkcat.plist` 实现，无需管理员密码
- **云端 CI 实测**：已在 GitHub Actions `macOS 15.8.3 (x86_64)` 通过 `py_compile`、`--test`（含 `Hiragino Sans GB` / `STHeiti` 字体无 tofu 校验、`NSImage`、`Quartz` 空闲探测）、源码与冻结包 AppKit GUI 冒烟测试、`codesign --verify --deep --strict` 校验（[Run #52459210717](https://github.com/hzmhello/offwork-cat/actions/runs/52459210717)）
