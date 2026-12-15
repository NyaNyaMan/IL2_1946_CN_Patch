# 《IL-2 Sturmovik: 1946》简体中文汉化补丁

适用于 Steam 版 [**IL-2 Sturmovik: 1946**](https://store.steampowered.com/app/15320/)（Steam AppID: `15320`，版本 `4.13.4`）的**零游戏本体**简体中文汉化补丁。安装时完全在本地基于您正版游戏中的原始资源做按键键值/指纹级增量修补，并内置静态裁剪开源字体。

> **正版、合规与安全声明**
> - **零游戏本体与零版权字体**：本仓库及 Release 产物均**不包含**任何游戏原始文件（如 `files.SFS`、`il2fb.exe`）、原版英文对比库或受版权保护的系统字体。
> - **自动备份与一键还原**：首次安装前会自动将原版 `files.SFS` 与涉及修补的 `1,019` 个松散文本文件备份至游戏目录下的 `zh_backup\`（附完整 SHA-256 校验清单），支持随时一键无损还原为英文原版（还原后可通过 Steam 验证游戏文件完整性）。
> - **高分辨率防闪退保护**：针对原版 `il2_core.dll` 字体渲染引擎在 `1920×1080` 及 `2K/4K` 分辨率下的 `128` 页纹理栈溢出缺陷，补丁已自动钳制非 LCD 字体的 `[CharSize]` 安全上限（`≤ 17`），彻底消除高分启动闪退。

---

## 汉化效果预览

**主菜单与功能入口**
![主菜单汉化预览](docs/previews/main_menu.jpg)

**战役长篇简报与开源黑体渲染**
![战役简报汉化预览](docs/previews/campaign_briefing.jpg)

---

## 下载与安装

请前往本仓库右侧 **[Releases](../../releases)** 页面下载最新版附件：
- Windows 用户下载 **`IL2_1946_ZH_Patcher.exe`**（独立图形界面安装器，无需 Python 环境）
- Linux / Steam Deck（Proton）或需源码审计的用户下载 **`IL2_1946_ZH_Patch_Source.zip`**（纯 Python 3.10+ 标准库 + Tkinter，零第三方依赖）

### Windows 安装步骤（图形界面版）
1. 确保游戏 `il2fb.exe` 已完全退出。
2. 双击运行 **`IL2_1946_ZH_Patcher.exe`**（安装器会自动扫描常见 Steam / GOG 路径，也可点击 **“浏览...”** 手动选择包含 `files.SFS` 与 `il2fb.exe` 的游戏根目录）。
3. 点击 **“一键安装 / 更新汉化”**，等待进度条提示完成即可从 Steam 正常启动游戏。

### Linux / Steam Deck / 源码版使用方法
解压 **`IL2_1946_ZH_Patch_Source.zip`** 后运行：
```bash
# 图形界面（需 tkinter）
python patcher_gui.py

# 命令行安装
python patcher_cli.py install --game-dir "/path/to/IL 2 Sturmovik 1946"

# 校验安装结果
python patcher_cli.py verify --game-dir "/path/to/IL 2 Sturmovik 1946"
```

### 一键卸载还原
- 再次运行 `IL2_1946_ZH_Patcher.exe` 点击 **“一键还原英文原版”**（或运行 `python patcher_cli.py uninstall --game-dir "..."`），安装器会从 `zh_backup\` 逐字节恢复原版文件、核对 SHA-256 一致性并清理备份目录。

---

## 汉化覆盖范围与技术特性

- **完整本地化覆盖**：
  - **界面与操作**：主菜单、设置、快速任务编辑器、通用窗口弹窗（`GWindow` `14` 条）、操作按键绑定动作名（保留物理键位名以免破坏按键配置）
  - **任务编辑器（FMB）与单位名**：编辑器菜单与状态栏、`937` 条地面/装甲/车辆/列车/舰艇/高炮与灯光烟火单位名
  - **飞行与战斗信息**：无线电指令菜单、飞行 HUD 字幕（`334` 条）与状态提示（`434` 条）、任务结算、挂载方案、阵营/国家名、地图列表
  - **机型与百科简介**：`407` 型统一机型显示名（5 语文件对齐）、`206` 型飞机详细简介、`145` 型地面与舰艇单位简介
  - **单人 / 战役 / 动态战役 / 训练**：`219` 个单人任务简报、`38` 个战役目录简报与 `18` 国勋章/军衔、`412_Demo_Missions` 滑行演示任务、`37` 个动态战役列表/简介/战区（`DGen/campaigns*.dat`）、`9` 份太平洋动态战役胜败结局、训练课程列表（`25` 条）及全部 `25` 集教学录像屏幕字幕（`1,107` 条）
- **内置开源字库与去重打包**：
  - 采用基于 Google **Noto Sans SC**（SIL Open Font License 1.1）静态实例化并按实际码点（`3,076` 字形）裁剪的 Regular / Bold 纯 `glyf` TrueType 字库，兼容原版老式 FreeType 1.x 渲染管线。
  - SFS 打包器支持 SHA-256 内容去重，重打包后 `files.SFS` 仅约 `41.6 MB`（相比未去重方案缩减近 38%）。
- **暂未修改部分**：语音音频、座舱贴图、联机 `Missions\Net` 及动态战役运行时拼接语句库 `DGen\*Message*.dat` 按约定保持原版。

---

## 常见问题排查

- **Q：旧版本补丁包在高分辨率（`1920×1080` 及以上）启动 4 秒闪退怎么办？**
  - 请升级并使用 `v1.0` 版重新点击 **“一键安装 / 更新汉化”**。若已安装了旧版，安装器会自动基于 `zh_backup\` 内的原版重新生成，将 `[CharSize]` 钳制在 `17` 以内并写入精简后的静态字库。
- **Q：Windows SmartScreen 弹出未知发布者提示？**
  - 本项目为开源构建且未购买商业代码签名证书；您既可检查源码与 SHA-256 校验值，也可以直接下载 `IL2_1946_ZH_Patch_Source.zip` 用本机 Python 运行安装。
- **Q：游戏无法覆盖安装，提示 `il2fb.exe` 正在运行？**
  - 请先彻底退出游戏再安装或还原，避免系统锁定 `files.SFS`。

---

## 仓库结构与自行构建

```text
├── data/
│   ├── loose/              # 8 份松散属性/训练/动态战役增量译文 JSON
│   └── sfs/                # 15 份 SFS 内置资源增量译文 JSON
├── docs/previews/          # 汉化效果预览图
├── fonts/                  # Noto Sans SC 静态裁剪字体子集 + SIL OFL 1.1 协议
├── src/                    # 零外部依赖核心源码（SFS 读写去重、properties 编解码、GUI/CLI）
├── tests/                  # 合规审计与往返测试（传入 IL2_GAME_DIR 可跑完整模拟安装/还原）
├── tools/                  # 文本质检（qa_check.py）、字体子集化与 Release 打包工具
├── LICENSE                 # 源码与译文数据采用 MIT 协议
└── README.md
```

### 文本质检与自行构建 Release
```bash
# 运行严格文本质检（0 P0 / P1 缺陷）
python tools/qa_check.py --strict

# 合规与 EXE 冒烟测试（可选设置 IL2_GAME_DIR="..." 启用完整模拟安装与逐字节还原测试）
python tests/test_roundtrip.py

# 重新构建 payload.zip、源码压缩包与单文件 EXE（需 PyInstaller）
python tools/build_release.py
```

---

## 开源许可

- 补丁工具源码（`src/`、`tools/`、`tests/`）与纯中文译文增量数据（`data/`）基于 [**MIT License**](LICENSE) 开源。
- 随附裁剪字体子集衍生自 **Noto Sans SC**，遵循 [**SIL Open Font License 1.1**](fonts/OFL-1.1.txt)。
