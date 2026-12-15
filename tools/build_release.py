# -*- coding: utf-8 -*-
"""Build zero-asset payload.zip, auditable source zip, README, and PyInstaller EXE."""
import argparse
import os
import shutil
import subprocess
import sys
import zipfile

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ENG_DIR = os.path.dirname(SCRIPT_DIR)
SRC_DIR = os.path.join(ENG_DIR, 'src')
DATA_DIR = os.path.join(ENG_DIR, 'data')
FONTS_DIR = os.path.join(ENG_DIR, 'fonts')
BUILD_DIR = os.path.join(ENG_DIR, 'build')
DIST_DIR = os.path.join(ENG_DIR, 'dist')

sys.path.insert(0, SRC_DIR)
import patch_engine as pe
import patcher_cli

README_TEXT = """# 《IL-2 Sturmovik 1946》简体中文汉化补丁使用说明（无本体版）

## 1. 补丁特点与合规说明
- **零游戏本体**：补丁包不包含任何游戏原版文件、原版英文或受版权保护的系统字体。安装时基于您本机的原版游戏文件做增量修补。
- **内置开源字体**：随附按实际字库裁剪的静态 **Noto Sans SC**（Regular / Bold，SIL Open Font License 1.1），无需额外安装系统字体，兼容 Windows 与 Linux Proton 环境，并已钳制高分辨率字号上限（1080p/2K/4K 无纹理图集溢出闪退）。
- **自动备份与一键还原**：首次安装会自动将原版 `files.SFS` 及涉及修改的松散属性文件备份至游戏目录下的 `zh_backup\\`（含 SHA-256 校验清单），支持随时一键还原至英文原版。

## 2. 覆盖范围
- 菜单界面、通用窗口按钮（GWindow）、设置与操作按键表、任务编辑器（FMB）与静态物体名
- 无线电菜单、飞行 HUD 字幕与状态提示、任务结算
- 地图列表、挂载列表、阵营/国家名、407 型统一命名与 206 型飞机简介、145 型地面/舰艇单位简介及 937 条地面/舰艇单位名
- 219 个单人任务简报、38 个战役目录简报、18 国勋章与军衔、37 个动态战役列表/简介/战区、9 份太平洋动态战役胜败结局、`412_Demo_Missions` 滑行演示任务
- 训练教程课程列表及全部 25 集教学录像屏幕字幕（1,107 条）
- *注：语音音频、座舱贴图、联机 `Missions\\Net` 与动态战役运行时拼接语句库 `DGen\\*MessageEn.dat` 暂保持原版未动。*

## 3. 安装与卸载方法
### 图形界面版（`IL2_1946_ZH_Patcher.exe`）
1. 确保游戏 `il2fb.exe` 已完全退出；
2. 双击运行 `IL2_1946_ZH_Patcher.exe`（程序会自动搜索常见 Steam 目录，也可点击“浏览...”手动选择游戏根目录）；
3. 点击 **“一键安装 / 更新汉化”**，等待进度条完成即可启动游戏；
4. 如需恢复英文原版，再次运行安装器点击 **“一键还原英文原版”** 即可。

### 源码版（`IL2_1946_ZH_Patch_Source.zip`）
解压后需 Python 3.10+ 环境（仅使用标准库 + Tkinter，无需第三方依赖）：
- 图形界面：`python patcher_gui.py`
- 命令行安装：`python patcher_cli.py install --game-dir "你的游戏目录"`
- 命令行还原：`python patcher_cli.py uninstall --game-dir "你的游戏目录"`
"""


def build_payload_zip() -> str:
    os.makedirs(BUILD_DIR, exist_ok=True)
    payload_zip = os.path.join(BUILD_DIR, 'payload.zip')
    with zipfile.ZipFile(payload_zip, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for sub in ('sfs', 'loose'):
            d = os.path.join(DATA_DIR, sub)
            for fn in sorted(os.listdir(d)):
                if fn.endswith('.json'):
                    zf.write(os.path.join(d, fn), f'data/{sub}/{fn}')
        for fn in ('NotoSansSC-Regular-subset.ttf', 'NotoSansSC-Bold-subset.ttf', 'OFL-1.1.txt'):
            p = os.path.join(FONTS_DIR, fn)
            if not os.path.isfile(p):
                raise FileNotFoundError(f'Missing font asset: {p}')
            zf.write(p, f'fonts/{fn}')

    store = pe.PayloadStore(payload_zip)
    try:
        rc = patcher_cli.verify_payload(store)
        if rc != 0:
            raise RuntimeError('Payload compliance verification failed!')
    finally:
        store.close()
    print(f'Built payload.zip: {os.path.getsize(payload_zip):,} B')
    return payload_zip


def build_source_zip(payload_zip: str) -> str:
    os.makedirs(DIST_DIR, exist_ok=True)
    readme_p = os.path.join(DIST_DIR, 'README_使用说明.md')
    with open(readme_p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(README_TEXT)

    src_zip = os.path.join(DIST_DIR, 'IL2_1946_ZH_Patch_Source.zip')
    with zipfile.ZipFile(src_zip, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for fn in ('sfs_core.py', 'prop_codec.py', 'patch_engine.py', 'patcher_cli.py', 'patcher_gui.py'):
            zf.write(os.path.join(SRC_DIR, fn), fn)
        zf.write(payload_zip, 'payload.zip')
        zf.write(readme_p, 'README_使用说明.md')
    print(f'Built source archive: {src_zip} ({os.path.getsize(src_zip):,} B)')
    return src_zip


def build_exe(payload_zip: str) -> str:
    os.makedirs(DIST_DIR, exist_ok=True)
    work_dir = os.path.join(BUILD_DIR, 'pyi_work')
    spec_dir = os.path.join(BUILD_DIR, 'pyi_spec')
    os.makedirs(work_dir, exist_ok=True)
    os.makedirs(spec_dir, exist_ok=True)

    cmd = [
        sys.executable, '-m', 'PyInstaller',
        '--noconfirm',
        '--clean',
        '--onefile',
        '--windowed',
        '--name', 'IL2_1946_ZH_Patcher',
        '--distpath', DIST_DIR,
        '--workpath', work_dir,
        '--specpath', spec_dir,
        '--paths', SRC_DIR,
        '--add-data', f'{payload_zip};.',
        os.path.join(SRC_DIR, 'patcher_gui.py'),
    ]
    print('Running:', ' '.join(cmd))
    subprocess.check_call(cmd)
    exe_path = os.path.join(DIST_DIR, 'IL2_1946_ZH_Patcher.exe')
    if not os.path.isfile(exe_path):
        raise FileNotFoundError(f'EXE was not created: {exe_path}')
    print(f'Built EXE: {exe_path} ({os.path.getsize(exe_path):,} B)')
    return exe_path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--skip-exe', action='store_true')
    args = parser.parse_args()
    payload_zip = build_payload_zip()
    build_source_zip(payload_zip)
    if not args.skip_exe:
        build_exe(payload_zip)


if __name__ == '__main__':
    main()
