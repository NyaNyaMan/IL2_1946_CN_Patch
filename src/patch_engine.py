# -*- coding: utf-8 -*-
"""Zero-game-asset semantic patch engine for IL-2 Sturmovik 1946."""
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile

from prop_codec import patch_dgen_campaign_dat_bytes, patch_properties_bytes, patch_training_msg_bytes
from sfs_core import SFS, build_sfs_dedup

UI_FP = -3938912103049102305
RADIO_FP = -4572158286149114705
MAP_FP = -1577196948144356741
LOADOUT_FP = 760850018520675389
RESULT_FP = -3904138769845967221
NAME_FPS = (
    2298794044832029145,
    -1968971582302911419,
    -6767774851373597471,
    -7247648883565145137,
    1230506419426992161,
)
CTRL_FP = -1118599659680069487
FMB_FP = 4320649825543765029
UNIT_FP1 = 3888914523505754309
UNIT_FP2 = -4421024443735770313
UNIT_FP3 = -1462430970325372257
AC_FP = 8887090973947559771
FACTION_FP = -2140354475746604237
GWINDOW_FP = -3956613495283514521
UNIT_NAMES_FP = -5968922196254424939

TTF_REG = -3616772888005123366
TTF_BOLD = 3852331609147440552
TTF_COUR_REG = 3754647809607863320
TTF_COUR_BOLD = 6827362281331077632

FONT_TARGETS = (b'arial.ttf', b'arialbd.ttf', b'cour.ttf', b'courbd.ttf')
# il2_core.dll TTTextureFont::Load allocates a fixed 128-entry stack array of 128x128 textures
# and renders glyphs at 96 DPI (ppem = CharSize * 96 / 72); >17 exceeds 128 pages at 1920x1080+.
MAX_CHAR_SIZE = 17
BACKUP_DIRNAME = 'zh_backup'


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        while True:
            chunk = f.read(1 << 20)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def atomic_write_bytes(path: str, data: bytes) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = path + '.zhtmp'
    with open(tmp_path, 'wb') as f:
        f.write(data)
    os.replace(tmp_path, path)


def atomic_copy_file(src: str, dst: str) -> None:
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    tmp_path = dst + '.zhtmp'
    shutil.copyfile(src, tmp_path)
    os.replace(tmp_path, dst)


def is_game_running() -> bool:
    """Return True if il2fb.exe is currently running on Windows."""
    if sys.platform != 'win32':
        return False
    try:
        out = subprocess.check_output(
            ['tasklist', '/FI', 'IMAGENAME eq il2fb.exe', '/NH'],
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
            text=True,
            errors='replace',
        )
        return 'il2fb.exe' in out.lower()
    except Exception:
        return False


def detect_game_dirs() -> list[str]:
    """Scan common Steam/GOG install locations for IL-2 Sturmovik 1946."""
    candidates = []
    for drv in ('C', 'D', 'E', 'F', 'G'):
        for sub in (
            rf'{drv}:\SteamLibrary\steamapps\common\IL 2 Sturmovik 1946',
            rf'{drv}:\Program Files (x86)\Steam\steamapps\common\IL 2 Sturmovik 1946',
            rf'{drv}:\Program Files\Steam\steamapps\common\IL 2 Sturmovik 1946',
            rf'{drv}:\Games\IL-2 Sturmovik 1946',
            rf'{drv}:\IL 2 Sturmovik 1946',
        ):
            if os.path.isfile(os.path.join(sub, 'files.SFS')):
                candidates.append(sub)
    return candidates


def validate_game_dir(game_dir: str) -> tuple[bool, str]:
    if not game_dir or not os.path.isdir(game_dir):
        return False, '所选目录不存在。'
    if not os.path.isfile(os.path.join(game_dir, 'files.SFS')):
        return False, '目录下未找到 files.SFS，请确认这是《IL-2 Sturmovik 1946》游戏根目录。'
    if not os.path.isfile(os.path.join(game_dir, 'i18n', 'hud_msg.properties')):
        return False, '目录下未找到 i18n\\hud_msg.properties。'
    if not os.path.isdir(os.path.join(game_dir, 'Missions')):
        return False, '目录下未找到 Missions 文件夹。'
    return True, '游戏目录校验通过。'


class PayloadStore:
    """Loads pure-translation JSONs and subsetted open-source fonts from payload.zip or directory."""

    def __init__(self, source_path: str | None = None):
        self.source_path = source_path or self._find_default_source()
        self._zip: zipfile.ZipFile | None = None
        if os.path.isfile(self.source_path) and self.source_path.lower().endswith('.zip'):
            self._zip = zipfile.ZipFile(self.source_path, 'r')
        elif not os.path.isdir(self.source_path):
            raise FileNotFoundError(f'Payload not found: {self.source_path}')

    @staticmethod
    def _find_default_source() -> str:
        bases = []
        if hasattr(sys, '_MEIPASS'):
            bases.append(sys._MEIPASS)
        here = os.path.dirname(os.path.abspath(__file__))
        bases.extend([here, os.path.dirname(here)])
        for b in bases:
            zp = os.path.join(b, 'payload.zip')
            if os.path.isfile(zp):
                return zp
            if os.path.isdir(os.path.join(b, 'data')) and os.path.isdir(os.path.join(b, 'fonts')):
                return b
        raise FileNotFoundError('Could not locate payload.zip or data/+fonts/ directory.')

    def read_bytes(self, rel_path: str) -> bytes:
        rel = rel_path.replace('\\', '/')
        if self._zip is not None:
            return self._zip.read(rel)
        with open(os.path.join(self.source_path, rel.replace('/', os.sep)), 'rb') as f:
            return f.read()

    def read_json(self, rel_path: str):
        return json.loads(self.read_bytes(rel_path).decode('utf-8'))

    def list_files(self) -> list[str]:
        if self._zip is not None:
            return sorted(n for n in self._zip.namelist() if not n.endswith('/'))
        out = []
        for dp, _, fns in os.walk(self.source_path):
            for fn in fns:
                p = os.path.join(dp, fn)
                out.append(os.path.relpath(p, self.source_path).replace('\\', '/'))
        return sorted(out)

    def collect_all_codepoints(self) -> list[int]:
        chars = set()
        for name in self.list_files():
            if name.startswith('data/') and name.endswith('.json'):
                obj = self.read_json(name)
                stack = [obj]
                while stack:
                    cur = stack.pop()
                    if isinstance(cur, dict):
                        stack.extend(cur.values())
                    elif isinstance(cur, str):
                        for ch in cur:
                            if ord(ch) > 0x7F:
                                chars.add(ord(ch))
        base = (
            set(range(0x20, 0x7F))
            | set(range(0xA0, 0x180))
            | set(range(0x2010, 0x2028))
            | set(range(0x2018, 0x2020))
        )
        return sorted(base | chars)

    def close(self) -> None:
        if self._zip is not None:
            self._zip.close()
            self._zip = None


def _clamp_charsize_block(raw_bytes: bytes, max_char_size: int) -> bytes:
    """Clamp [CharSize] entries to max_char_size to avoid TTTextureFont 128-page stack overflow."""
    def repl_section(sec_m: re.Match) -> bytes:
        header = sec_m.group(1)
        body = sec_m.group(2)

        def repl_line(ln_m: re.Match) -> bytes:
            sz = int(ln_m.group(2))
            clamped = min(sz, max_char_size)
            return ln_m.group(1) + str(clamped).encode('ascii') + ln_m.group(3)

        new_body = re.sub(rb'^([ \t]*\d+[ \t]+)(\d+)(.*)$', repl_line, body, flags=re.MULTILINE)
        return header + new_body

    return re.sub(rb'(\[CharSize\]\r?\n)([\s\S]*?)(?=\r?\n\[)', repl_section, raw_bytes)


def patch_font_cfg(
    raw_bytes: bytes,
    codes: list[int],
    max_char_size: int = MAX_CHAR_SIZE,
) -> tuple[bytes, bool]:
    """Idempotently clamp [CharSize] and inject [Code] after [_CodePage] ascii/ansi."""
    if not (raw_bytes[:11] == b'[ClassInfo]' and b'TTTextureFont' in raw_bytes):
        return raw_bytes, False
    if not any(t in raw_bytes for t in FONT_TARGETS):
        return raw_bytes, False

    cleaned = re.sub(rb'\r?\n\[Code\][\s\S]*?(?=\r?\n//|\Z)', b'', raw_bytes)
    cleaned = _clamp_charsize_block(cleaned, max_char_size)
    m = re.search(rb'\[_CodePage\]\s*\r?\n\s*(?:ascii|ansi)[ \t]*', cleaned)
    if not m:
        return raw_bytes, False
    block = b'\r\n[Code]\r\n' + b''.join(f'0x{c:04X}\r\n'.encode('ascii') for c in codes)
    return cleaned[:m.end()] + block + cleaned[m.end():], True


def _target_loose_files(store: PayloadStore) -> list[tuple[str, dict, dict]]:
    """Return list of (rel_game_path, kv_map, options) for all loose files."""
    plan = []
    hud_kv = store.read_json('data/loose/hud_msg.json')
    plan.append(('i18n/hud_msg.properties', hud_kv, {'min_pad': 48, 'numeric_keys': False}))

    single = store.read_json('data/loose/single.json')
    for rel, fields in single.items():
        plan.append((f'Missions/Single/{rel}', fields, {'min_pad': 1, 'numeric_keys': False}))

    campaign = store.read_json('data/loose/campaign.json')
    for rel, fields in campaign.items():
        plan.append((f'Missions/Campaign/{rel}', fields, {'min_pad': 1, 'numeric_keys': False}))

    career = store.read_json('data/loose/career.json')
    for rel, fields in career.items():
        plan.append((f'Missions/Campaign/{rel}', fields, {'min_pad': 8, 'numeric_keys': True}))

    demo = store.read_json('data/loose/demo.json')
    for rel, fields in demo.items():
        plan.append((f'Missions/412_Demo_Missions/{rel}', fields, {'min_pad': 1, 'numeric_keys': False}))

    dgen_endings = store.read_json('data/loose/dgen_endings.json')
    for fn, fields in dgen_endings.items():
        plan.append((f'DGen/{fn}', fields, {'min_pad': 1, 'numeric_keys': False}))

    dgen_campaigns = store.read_json('data/loose/dgen_campaigns.json')
    for fn, entry in dgen_campaigns.items():
        plan.append((f'DGen/{fn}', entry, {'is_dgen_campaign': True}))

    training_list = store.read_json('data/loose/training_list.json')
    plan.append(('Training/all.properties', training_list, {'min_pad': 32, 'numeric_keys': False}))

    training_msgs = store.read_json('data/loose/training_msgs.json')
    for fn, cues in training_msgs.items():
        plan.append((f'Training/{fn}', cues, {'is_training_msg': True}))

    return plan


def get_install_status(game_dir: str) -> str:
    manifest_p = os.path.join(game_dir, BACKUP_DIRNAME, 'manifest.json')
    if os.path.isfile(manifest_p):
        return 'installed'
    if os.path.isfile(os.path.join(game_dir, 'files.SFS')):
        return 'uninstalled'
    return 'invalid'


def install_patch(
    game_dir: str,
    store: PayloadStore,
    log_cb=None,
    progress_cb=None,
    check_running: bool = True,
) -> dict:
    """Install Chinese localization patch cleanly using local game files + pure-zh payload."""
    def log(msg: str) -> None:
        if log_cb:
            log_cb(msg)

    def prog(pct: int, label: str = '') -> None:
        if progress_cb:
            progress_cb(pct, label)

    ok, reason = validate_game_dir(game_dir)
    if not ok:
        raise RuntimeError(reason)
    if check_running and is_game_running():
        raise RuntimeError('检测到游戏 il2fb.exe 正在运行，请先关闭游戏后再安装补丁。')

    prog(2, '正在准备原版备份...')
    backup_root = os.path.join(game_dir, BACKUP_DIRNAME)
    manifest_path = os.path.join(backup_root, 'manifest.json')
    loose_plan = _target_loose_files(store)

    tracked = ['files.SFS']
    for rel, _, _ in loose_plan:
        if os.path.isfile(os.path.join(game_dir, rel.replace('/', os.sep))):
            tracked.append(rel)

    if not os.path.isfile(manifest_path):
        log('首次安装：正在创建原版文件备份至 zh_backup/ ...')
        os.makedirs(os.path.join(backup_root, 'files'), exist_ok=True)
        manifest_files = {}
        for idx, rel in enumerate(tracked):
            src = os.path.join(game_dir, rel.replace('/', os.sep))
            b_dst = os.path.join(backup_root, 'files', rel.replace('/', os.sep))
            os.makedirs(os.path.dirname(b_dst), exist_ok=True)
            shutil.copyfile(src, b_dst)
            manifest_files[rel] = {
                'size': os.path.getsize(src),
                'sha256': sha256_file(src),
            }
            if idx % 200 == 0:
                prog(2 + int(10 * idx / max(1, len(tracked))), f'备份原版 ({idx}/{len(tracked)})')

        atomic_write_bytes(
            manifest_path,
            json.dumps({'version': 1, 'files': manifest_files}, ensure_ascii=False, indent=2).encode('utf-8'),
        )
        log(f'原版备份完成：共备份 {len(manifest_files)} 个文件。')
    else:
        log('检测到已有 zh_backup 备份，将基于干净原版重新生成汉化...')
        existing_manifest = json.load(open(manifest_path, 'r', encoding='utf-8'))
        manifest_files = existing_manifest.get('files', {})
        added = 0
        for rel in tracked:
            if rel not in manifest_files:
                src = os.path.join(game_dir, rel.replace('/', os.sep))
                b_dst = os.path.join(backup_root, 'files', rel.replace('/', os.sep))
                os.makedirs(os.path.dirname(b_dst), exist_ok=True)
                shutil.copyfile(src, b_dst)
                manifest_files[rel] = {
                    'size': os.path.getsize(src),
                    'sha256': sha256_file(src),
                }
                added += 1
        if added:
            existing_manifest['files'] = manifest_files
            atomic_write_bytes(
                manifest_path,
                json.dumps(existing_manifest, ensure_ascii=False, indent=2).encode('utf-8'),
            )
            log(f'增量备份补充：已将新增涉及的 {added} 个原版文件归档至 zh_backup/。')

    manifest = json.load(open(manifest_path, 'r', encoding='utf-8'))

    def clean_source_path(rel: str) -> str:
        b_path = os.path.join(backup_root, 'files', rel.replace('/', os.sep))
        if rel in manifest['files'] and os.path.isfile(b_path):
            return b_path
        return os.path.join(game_dir, rel.replace('/', os.sep))

    # 1. Patch loose files
    prog(14, '正在修补松散文本与简报...')
    loose_ok = 0
    loose_skip = 0
    for idx, (rel, kv_map, opts) in enumerate(loose_plan):
        src_p = clean_source_path(rel)
        if not os.path.isfile(src_p):
            loose_skip += 1
            continue
        raw = open(src_p, 'rb').read()
        if opts.get('is_training_msg'):
            patched, _ = patch_training_msg_bytes(raw, kv_map)
        elif opts.get('is_dgen_campaign'):
            patched, _ = patch_dgen_campaign_dat_bytes(raw, kv_map)
        else:
            patched, _ = patch_properties_bytes(
                raw,
                kv_map,
                min_pad=opts['min_pad'],
                numeric_keys=opts['numeric_keys'],
            )
        dst_p = os.path.join(game_dir, rel.replace('/', os.sep))
        atomic_write_bytes(dst_p, patched)
        loose_ok += 1
        if idx % 150 == 0:
            prog(14 + int(18 * idx / max(1, len(loose_plan))), f'修补简报 ({idx}/{len(loose_plan)})')
    log(f'松散文件修补完成：{loose_ok} 个成功，{loose_skip} 个缺失跳过。')

    # 2. Load SFS payloads & fonts
    prog(34, '正在读取原版 files.SFS...')
    sfs_src = clean_source_path('files.SFS')
    sfs = SFS(sfs_src)
    blob = sfs.decompress_all()

    ui_kv = store.read_json('data/sfs/ui.json')
    radio_kv = store.read_json('data/sfs/radio.json')
    map_obj = store.read_json('data/sfs/map.json')
    names_kv = store.read_json('data/sfs/names.json')
    loadout_kv = store.read_json('data/sfs/loadout.json')
    result_kv = store.read_json('data/sfs/result.json')
    ctrl_kv = store.read_json('data/sfs/ctrl.json')
    fmb_kv = store.read_json('data/sfs/fmb.json')
    faction_kv = store.read_json('data/sfs/faction.json')
    u1_kv = store.read_json('data/sfs/unit1.json')
    u2_kv = store.read_json('data/sfs/unit2.json')
    u3_kv = store.read_json('data/sfs/unit3.json')
    ac_kv = store.read_json('data/sfs/aircraft.json')
    gwindow_kv = store.read_json('data/sfs/gwindow.json')
    unit_names_kv = store.read_json('data/sfs/unit_names.json')

    font_reg = store.read_bytes('fonts/NotoSansSC-Regular-subset.ttf')
    font_bold = store.read_bytes('fonts/NotoSansSC-Bold-subset.ttf')
    codes = store.collect_all_codepoints()

    prog(44, '正在修补 SFS 文本与字库配置...')
    entries = []
    patched_txt_cnt = 0
    patched_cfg_cnt = 0
    patched_ttf_cnt = 0

    for fp, idx, off, size, u1, attr, u2 in sfs.toc_rows:
        data = blob[off:off + size] if size else b''
        if fp == UI_FP:
            data, _ = patch_properties_bytes(data, ui_kv, min_pad=30)
            patched_txt_cnt += 1
        elif fp == RADIO_FP:
            data, _ = patch_properties_bytes(data, radio_kv, min_pad=30)
            patched_txt_cnt += 1
        elif fp == MAP_FP:
            data, _ = patch_properties_bytes(
                data,
                map_obj['entries'],
                min_pad=24,
                append_if_missing=map_obj.get('append_if_missing'),
            )
            patched_txt_cnt += 1
        elif fp in NAME_FPS:
            data, _ = patch_properties_bytes(data, names_kv, min_pad=20)
            patched_txt_cnt += 1
        elif fp == LOADOUT_FP:
            data, _ = patch_properties_bytes(data, loadout_kv, min_pad=20)
            patched_txt_cnt += 1
        elif fp == RESULT_FP:
            data, _ = patch_properties_bytes(data, result_kv, min_pad=24)
            patched_txt_cnt += 1
        elif fp == CTRL_FP:
            data, _ = patch_properties_bytes(data, ctrl_kv, min_pad=26)
            patched_txt_cnt += 1
        elif fp == FMB_FP:
            data, _ = patch_properties_bytes(data, fmb_kv, min_pad=26, preserve_ampersand=True)
            patched_txt_cnt += 1
        elif fp == UNIT_FP1:
            data, _ = patch_properties_bytes(data, u1_kv, min_pad=20)
            patched_txt_cnt += 1
        elif fp == UNIT_FP2:
            data, _ = patch_properties_bytes(data, u2_kv, min_pad=20)
            patched_txt_cnt += 1
        elif fp == UNIT_FP3:
            data, _ = patch_properties_bytes(data, u3_kv, min_pad=20)
            patched_txt_cnt += 1
        elif fp == AC_FP:
            data, _ = patch_properties_bytes(data, ac_kv, min_pad=22)
            patched_txt_cnt += 1
        elif fp == FACTION_FP:
            data, _ = patch_properties_bytes(data, faction_kv, min_pad=8)
            patched_txt_cnt += 1
        elif fp == GWINDOW_FP:
            data, _ = patch_properties_bytes(data, gwindow_kv, min_pad=32, preserve_ampersand=True)
            patched_txt_cnt += 1
        elif fp == UNIT_NAMES_FP:
            data, _ = patch_properties_bytes(data, unit_names_kv, min_pad=24)
            patched_txt_cnt += 1
        elif fp in (TTF_REG, TTF_COUR_REG):
            data = font_reg
            patched_ttf_cnt += 1
        elif fp in (TTF_BOLD, TTF_COUR_BOLD):
            data = font_bold
            patched_ttf_cnt += 1
        elif size:
            nd, changed_cfg = patch_font_cfg(data, codes)
            if changed_cfg:
                data = nd
                patched_cfg_cnt += 1

        entries.append({'fp': fp, 'index': idx, 'u1': u1, 'attr': attr, 'u2': u2, 'data': data})

    log(f'SFS 条目修补完成：文本 {patched_txt_cnt} 个、字体配置 {patched_cfg_cnt} 个、TTF {patched_ttf_cnt} 个。')

    def sfs_prog(done_chunks: int, total_chunks: int) -> None:
        pct = 50 + int(45 * done_chunks / max(1, total_chunks))
        prog(pct, f'重打包 files.SFS ({done_chunks}/{total_chunks} 块)')

    out_sfs = build_sfs_dedup(
        entries,
        comment=sfs.comment or b'Copyright (c) 1997-2006 Maddox Games Ltd.',
        unknown=sfs.unknown,
        compress_level=6,
        progress_cb=sfs_prog,
    )
    prog(96, '正在写入新的 files.SFS...')
    atomic_write_bytes(os.path.join(game_dir, 'files.SFS'), out_sfs)
    prog(100, '安装完成！')
    log(f'files.SFS 写入完成（{len(out_sfs):,} 字节）。汉化补丁安装成功！')

    return {
        'loose_patched': loose_ok,
        'loose_skipped': loose_skip,
        'sfs_text_patched': patched_txt_cnt,
        'sfs_cfg_patched': patched_cfg_cnt,
        'sfs_ttf_patched': patched_ttf_cnt,
        'sfs_size': len(out_sfs),
        'codepoints': len(codes),
    }


def uninstall_patch(
    game_dir: str,
    log_cb=None,
    progress_cb=None,
    remove_backup: bool = True,
    check_running: bool = True,
) -> dict:
    """Restore original game files from zh_backup/ and verify SHA-256."""
    def log(msg: str) -> None:
        if log_cb:
            log_cb(msg)

    def prog(pct: int, label: str = '') -> None:
        if progress_cb:
            progress_cb(pct, label)

    if check_running and is_game_running():
        raise RuntimeError('检测到游戏 il2fb.exe 正在运行，请先关闭游戏后再还原。')

    backup_root = os.path.join(game_dir, BACKUP_DIRNAME)
    manifest_path = os.path.join(backup_root, 'manifest.json')
    if not os.path.isfile(manifest_path):
        raise RuntimeError('未找到 zh_backup/manifest.json，无法执行自动还原。')

    manifest = json.load(open(manifest_path, 'r', encoding='utf-8'))
    files_map = manifest['files']
    total = len(files_map)
    restored = 0

    for idx, (rel, meta) in enumerate(files_map.items()):
        b_src = os.path.join(backup_root, 'files', rel.replace('/', os.sep))
        dst = os.path.join(game_dir, rel.replace('/', os.sep))
        if not os.path.isfile(b_src):
            raise RuntimeError(f'备份文件缺失：{rel}')
        atomic_copy_file(b_src, dst)
        actual_hash = sha256_file(dst)
        if actual_hash != meta['sha256']:
            raise RuntimeError(f'还原校验失败（SHA-256 不匹配）：{rel}')
        restored += 1
        if idx % 150 == 0 or idx + 1 == total:
            prog(int(95 * (idx + 1) / max(1, total)), f'正在还原 ({idx + 1}/{total})')

    if remove_backup:
        shutil.rmtree(backup_root)
        log('已清理 zh_backup 备份目录。')
    prog(100, '还原完成！')
    log(f'已成功还原 {restored} 个原版文件，SHA-256 校验全部一致。')
    return {'restored': restored}
