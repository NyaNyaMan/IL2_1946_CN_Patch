# -*- coding: utf-8 -*-
"""End-to-end compliance, install/upgrade/uninstall roundtrip, and EXE smoke tests."""
import hashlib
import io
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from fontTools.ttLib import TTFont

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ENG_DIR = os.path.dirname(SCRIPT_DIR)
SRC_DIR = os.path.join(ENG_DIR, 'src')

sys.path.insert(0, SRC_DIR)
import patch_engine as pe
import patcher_cli
from prop_codec import decode_prop_value
from sfs_core import SFS

SCRATCH_GAME = os.environ.get('IL2_MOCK_SCRATCH') or os.path.join(tempfile.gettempdir(), 'il2_1946_mock_game')


def sha256(p: str) -> str:
    return pe.sha256_file(p)


def _resolve_clean_game_source() -> tuple[str, str] | None:
    gdir = os.environ.get('IL2_GAME_DIR', '')
    if gdir and os.path.isdir(gdir):
        bak_files = os.path.join(gdir, 'zh_backup', 'files')
        sfs_p = os.path.join(bak_files, 'files.SFS') if os.path.isfile(os.path.join(bak_files, 'files.SFS')) else os.path.join(gdir, 'files.SFS')
        if os.path.isfile(sfs_p) and os.path.isdir(os.path.join(gdir, 'Missions')):
            return sfs_p, gdir
    return None


def setup_mock_game() -> dict[str, str] | None:
    resolved = _resolve_clean_game_source()
    if resolved is None:
        return None
    orig_sfs, src_root = resolved
    if os.path.exists(SCRATCH_GAME):
        shutil.rmtree(SCRATCH_GAME)
    os.makedirs(SCRATCH_GAME, exist_ok=True)
    shutil.copyfile(orig_sfs, os.path.join(SCRATCH_GAME, 'files.SFS'))
    os.makedirs(os.path.join(SCRATCH_GAME, 'i18n'), exist_ok=True)
    bak_hud = os.path.join(src_root, 'zh_backup', 'files', 'i18n', 'hud_msg.properties')
    live_hud = os.path.join(src_root, 'i18n', 'hud_msg.properties')
    shutil.copyfile(bak_hud if os.path.isfile(bak_hud) else live_hud, os.path.join(SCRATCH_GAME, 'i18n', 'hud_msg.properties'))
    shutil.copytree(os.path.join(src_root, 'Missions'), os.path.join(SCRATCH_GAME, 'Missions'), dirs_exist_ok=True)
    bak_missions = os.path.join(src_root, 'zh_backup', 'files', 'Missions')
    if os.path.isdir(bak_missions):
        shutil.copytree(bak_missions, os.path.join(SCRATCH_GAME, 'Missions'), dirs_exist_ok=True)
    # Strip known old-archive broken trailing lines in mock source to simulate clean original game files
    for broken_rel in (
        'Missions/Campaign/RU/ColdWinter/26ColdWinter.properties',
        'Missions/Campaign/RU/IL-2/Crimea1_1.properties',
        'Missions/Campaign/RU/IL-2/Crimea1_2.properties',
        'Missions/Campaign/RU/IL-2/Crimea1_3.properties',
    ):
        bp = os.path.join(SCRATCH_GAME, broken_rel.replace('/', os.sep))
        raw = open(bp, 'rb').read().decode('latin-1')
        kept = [ln for ln in raw.splitlines() if ln.startswith(('Name', 'Short', 'Description'))]
        open(bp, 'wb').write(('\n'.join(kept) + '\n').encode('latin-1'))

    # Stage synthetic mock DGen/*.properties, Training/all.properties, Training/*.msg matching clean originals
    dgen_endings = json.load(open(os.path.join(ENG_DIR, 'data', 'loose', 'dgen_endings.json'), encoding='utf-8'))
    os.makedirs(os.path.join(SCRATCH_GAME, 'DGen'), exist_ok=True)
    for fn in dgen_endings:
        open(os.path.join(SCRATCH_GAME, 'DGen', fn), 'wb').write(b'Description Placeholder\r\n')

    dgen_campaigns = json.load(open(os.path.join(ENG_DIR, 'data', 'loose', 'dgen_campaigns.json'), encoding='utf-8'))
    for fn, entry in dgen_campaigns.items():
        lns = ['* Placeholder.', 'Dynamic campaign placeholder.']
        for tid in entry.get('theaters', {}):
            lns.append(f'{tid} Placeholder')
        open(os.path.join(SCRATCH_GAME, 'DGen', fn), 'wb').write(('\r\n'.join(lns) + '\r\n').encode('ascii'))

    tr_list = json.load(open(os.path.join(ENG_DIR, 'data', 'loose', 'training_list.json'), encoding='utf-8'))
    tr_dir = os.path.join(SCRATCH_GAME, 'Training')
    os.makedirs(tr_dir, exist_ok=True)
    open(os.path.join(tr_dir, 'all.properties'), 'wb').write(
        ''.join(f'{k} {k}\r\n' for k in tr_list).encode('ascii')
    )
    tr_msgs = json.load(open(os.path.join(ENG_DIR, 'data', 'loose', 'training_msgs.json'), encoding='utf-8'))
    for fn, cues in tr_msgs.items():
        lines = ['[all]']
        for ts in cues:
            lines.append(f'{ts}   Placeholder cue')
        if fn == 'IL-2_Introduction.msg':
            lines.append('11:50')
        open(os.path.join(tr_dir, fn), 'wb').write(('\r\n'.join(lines) + '\r\n').encode('ascii'))

    # Record initial SHA-256 of files.SFS and sample loose files (including German/Net untouched files)
    hashes = {}
    for dp, _, fns in os.walk(SCRATCH_GAME):
        for fn in fns:
            p = os.path.join(dp, fn)
            rel = os.path.relpath(p, SCRATCH_GAME).replace('\\', '/')
            hashes[rel] = sha256(p)
    print(f'Mock game staged: {len(hashes)} files')
    return hashes


def test_compliance() -> None:
    payload_zip = os.path.join(ENG_DIR, 'build', 'payload.zip')
    src_zip = os.path.join(ENG_DIR, 'dist', 'IL2_1946_ZH_Patch_Source.zip')
    for zp_path in (payload_zip, src_zip):
        assert os.path.isfile(zp_path), f'Missing {zp_path}'
        with zipfile.ZipFile(zp_path, 'r') as zf:
            names = zf.namelist()
            for n in names:
                nl = n.lower()
                assert 'simhei' not in nl, f'Forbidden SimHei in {zp_path}: {n}'
                assert 'files.sfs' not in nl and 'files_all' not in nl, f'Forbidden SFS in {zp_path}: {n}'
                assert '_src.json' not in nl and '_uniq.json' not in nl, f'Forbidden EN json in {zp_path}: {n}'
                assert 'missions/net' not in nl and '_de.properties' not in nl and '_fr.properties' not in nl, f'Forbidden untouched asset in {zp_path}: {n}'
    print('COMPLIANCE AUDIT PASSED.')


def _simulate_atlas_pages(ttf_bytes: bytes, codes: list[int], char_size: int, margin: int = 2) -> int:
    """Conservatively simulate il2_core.dll 96-DPI 128x128 texture atlas page count."""
    f = TTFont(io.BytesIO(ttf_bytes))
    upm = f['head'].unitsPerEm
    cmap = f.getBestCmap()
    glyf = f['glyf']
    scale = (char_size * 96.0 / 72.0) / upm
    cur_x = cur_y = next_y = 0
    pages = 1
    for cp in codes:
        gn = cmap.get(cp)
        if not gn:
            continue
        g = glyf[gn]
        if g.numberOfContours == 0:
            continue
        w = max(0, math.ceil(g.xMax * scale) - math.floor(g.xMin * scale)) + margin
        h = max(0, math.ceil(g.yMax * scale) - math.floor(g.yMin * scale)) + margin
        if w <= 0 or h <= 0 or w > 128 or h > 128:
            continue
        if cur_y + h > 128:
            pages += 1
            cur_x = cur_y = next_y = 0
        if cur_x + w > 128:
            cur_y = next_y
            cur_x = 0
            if cur_y + h > 128:
                pages += 1
                cur_x = cur_y = next_y = 0
        if cur_y + h > next_y:
            next_y = cur_y + h
        cur_x += w
    f.close()
    return pages


def test_roundtrip() -> None:
    payload_zip = os.path.join(ENG_DIR, 'build', 'payload.zip')
    before_hashes = setup_mock_game()
    if before_hashes is None:
        print('IL2_GAME_DIR not set; skipping local game roundtrip simulation.')
        return
    store = pe.PayloadStore(payload_zip)
    try:
        # 1. Fresh install
        res1 = pe.install_patch(SCRATCH_GAME, store, check_running=False)
        assert res1['loose_patched'] == 1019, f"Expected 1019 loose patched, got {res1['loose_patched']}"
        assert res1['sfs_text_patched'] == 19, f"Expected 19 SFS text patched, got {res1['sfs_text_patched']}"
        assert res1['sfs_cfg_patched'] == 11, f"Expected 11 SFS font cfgs patched, got {res1['sfs_cfg_patched']}"
        assert res1['sfs_ttf_patched'] == 4, f"Expected 4 SFS TTF slots patched, got {res1['sfs_ttf_patched']}"
        assert res1['sfs_size'] < 45_000_000, f"Expected dedup+subset SFS < 45MB, got {res1['sfs_size']}"
        assert patcher_cli.verify_installed(SCRATCH_GAME, store) == 0
        # Verify blank clear-screen timestamp in IL-2_Introduction.msg was preserved intact
        il2_intro = open(os.path.join(SCRATCH_GAME, 'Training', 'IL-2_Introduction.msg'), 'rb').read().decode('ascii')
        assert '\r\n11:50\r\n' in il2_intro, 'Blank clear-screen cue 11:50 was not preserved!'

        # Verify untouched files (Net, _de, _fr, _cs) remained identical
        for rel, h in before_hashes.items():
            if rel.startswith('Missions/Net/') or rel.endswith(('_de.properties', '_fr.properties', '_cs.properties', '_pl.properties', '_ru.properties')):
                assert sha256(os.path.join(SCRATCH_GAME, rel.replace('/', os.sep))) == h, f'Untouched file modified: {rel}'

        # Verify newly fixed entries inside patched SFS & loose files
        sfs = SFS(os.path.join(SCRATCH_GAME, 'files.SFS'))
        blob = sfs.decompress_all()
        fp_map = {fp: blob[off:off + size] for fp, idx, off, size, u1, attr, u2 in sfs.toc_rows if size}
        ac_dec = decode_prop_value(fp_map[pe.AC_FP].decode('ascii'))
        assert 'literally' not in ac_dec and 'priorities' not in ac_dec and 'witches' not in ac_dec
        res_dec = decode_prop_value(fp_map[pe.RESULT_FP].decode('ascii'))
        assert '紧急加力已启用！' in res_dec and '混合比：全富油' in res_dec

        # Verify all 11 patched font configs stay safely below the 128-page stack array limit
        reg_ttf = fp_map[pe.TTF_REG]
        bold_ttf = fp_map[pe.TTF_BOLD]
        checked_cfgs = 0
        for fp, d in fp_map.items():
            if d[:11] == b'[ClassInfo]' and b'TTTextureFont' in d and any(t in d for t in pe.FONT_TARGETS):
                m_cs = re.search(rb'\[CharSize\]\r?\n([\s\S]*?)(?=\r?\n\[)', d)
                assert m_cs, f'Missing [CharSize] in fp={fp}'
                sizes = [int(x) for x in re.findall(rb'^[ \t]*\d+[ \t]+(\d+)', m_cs.group(1), flags=re.MULTILINE)]
                assert sizes and max(sizes) <= pe.MAX_CHAR_SIZE, f'Unclamped CharSize in fp={fp}: {sizes}'
                codes = [int(x, 16) for x in re.findall(rb'^0x([0-9A-Fa-f]+)', d, flags=re.MULTILINE)]
                ttf_bytes = bold_ttf if (b'arialbd.ttf' in d or b'courbd.ttf' in d) else reg_ttf
                pages = _simulate_atlas_pages(ttf_bytes, codes, max(sizes), margin=2)
                assert pages <= 120, f'Atlas overflow risk in fp={fp}: {pages} pages at size={max(sizes)}'
                checked_cfgs += 1
        assert checked_cfgs == 11, f'Expected 11 checked font cfgs, got {checked_cfgs}'
        print(f'FONT ATLAS SAFETY PASSED ({checked_cfgs} configs, max_size={pe.MAX_CHAR_SIZE}).')

        # 2. Second install (idempotency / re-upgrade from zh_backup)
        sfs_hash_1 = sha256(os.path.join(SCRATCH_GAME, 'files.SFS'))
        res2 = pe.install_patch(SCRATCH_GAME, store, check_running=False)
        sfs_hash_2 = sha256(os.path.join(SCRATCH_GAME, 'files.SFS'))
        assert sfs_hash_1 == sfs_hash_2, 'Re-install was not deterministic/idempotent!'
        print('IDEMPOTENT RE-INSTALL PASSED.')

        # 3. Uninstall and verify byte-for-byte restoration
        pe.uninstall_patch(SCRATCH_GAME, remove_backup=True, check_running=False)
        assert not os.path.exists(os.path.join(SCRATCH_GAME, pe.BACKUP_DIRNAME))
        for rel, h in before_hashes.items():
            actual = sha256(os.path.join(SCRATCH_GAME, rel.replace('/', os.sep)))
            assert actual == h, f'Restore hash mismatch for {rel}'
        print(f'UNINSTALL BYTE-FOR-BYTE RESTORE PASSED ({len(before_hashes)} files verified).')
    finally:
        store.close()


def test_exe_smoke() -> None:
    exe_p = os.path.join(ENG_DIR, 'dist', 'IL2_1946_ZH_Patcher.exe')
    if os.path.isfile(exe_p):
        out = subprocess.check_output([exe_p, '--verify-payload'], text=True, encoding='utf-8', errors='replace')
        print('EXE SMOKE:', out.strip())
        assert 'PAYLOAD OK' in out
    else:
        print('EXE not built yet, skipping EXE smoke.')


if __name__ == '__main__':
    test_compliance()
    test_roundtrip()
    test_exe_smoke()
