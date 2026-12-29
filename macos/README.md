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

### 方式一：直接下载 `.dmg` / `.zip`（推荐，Apple Silicon `arm64`）

从 [GitHub Releases](https://github.com/hzmhello/offwork-cat/releases) 下载：

- `OffWorkCat-v1.0.0-macOS-arm64.dmg`（拖入 `Applications` 即可）
- 或 `OffWorkCat-v1.0.0-macOS-arm64.zip`（解压得到 `OffWorkCat.app`）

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

- **系统版本**：macOS 12.0 Monterey 及以上（构建产物默认 `arm64`，Intel Mac 推荐直接从源码运行或本地打包）
- **可选权限**：如需自动停靠在其他软件窗口顶部，可在「系统设置 → 隐私与安全性 → 屏幕录制 / 辅助功能」中按需授权
- **开机自启**：通过 `~/Library/LaunchAgents/com.hzmhello.offworkcat.plist` 实现，无需管理员密码
- **云端 CI 说明**：本版本的 `.app` / `.dmg` / `.zip` 由 GitHub Actions `macos-latest` 自动构建并通过了 `--test`、代码签名校验与实际启动冒烟测试
