# -*- coding: utf-8 -*-
"""Command-line interface and payload verifier for the IL-2 1946 Chinese Patcher."""
import argparse
import os
import re
import sys

from prop_codec import decode_prop_value
from sfs_core import SFS
import patch_engine as pe


def verify_payload(store: pe.PayloadStore) -> int:
    files = store.list_files()
    bad = []
    for f in files:
        fl = f.lower()
        if any(x in fl for x in ('simhei', 'files.sfs', 'files_all', '_src.json', '_uniq.json', '_de.properties', '_fr.properties', '_cs.properties', 'missions/net')):
            bad.append(f)
    if bad:
        print('COMPLIANCE FAIL:', bad)
        return 1

    need = [
        'fonts/NotoSansSC-Regular-subset.ttf',
        'fonts/NotoSansSC-Bold-subset.ttf',
        'fonts/OFL-1.1.txt',
        'data/sfs/ui.json',
        'data/sfs/aircraft.json',
        'data/sfs/gwindow.json',
        'data/sfs/unit_names.json',
        'data/loose/campaign.json',
        'data/loose/single.json',
        'data/loose/hud_msg.json',
        'data/loose/demo.json',
        'data/loose/dgen_endings.json',
        'data/loose/dgen_campaigns.json',
        'data/loose/training_list.json',
        'data/loose/training_msgs.json',
    ]
    missing = [n for n in need if n not in files]
    if missing:
        print('MISSING PAYLOAD FILES:', missing)
        return 1

    codes = store.collect_all_codepoints()
    print(f'PAYLOAD OK: {len(files)} files, {len(codes)} target codepoints, zero game assets.')
    return 0


def verify_installed(game_dir: str, store: pe.PayloadStore) -> int:
    ok, msg = pe.validate_game_dir(game_dir)
    if not ok:
        print('VERIFY FAIL:', msg)
        return 1
    sfs_p = os.path.join(game_dir, 'files.SFS')
    s = SFS(sfs_p)
    blob = s.decompress_all()
    reg_bytes = store.read_bytes('fonts/NotoSansSC-Regular-subset.ttf')
    bold_bytes = store.read_bytes('fonts/NotoSansSC-Bold-subset.ttf')

    fp_map = {fp: blob[off:off + size] for fp, idx, off, size, u1, attr, u2 in s.toc_rows if size}
    assert fp_map[pe.TTF_REG] == reg_bytes, 'TTF_REG mismatch'
    assert fp_map[pe.TTF_COUR_REG] == reg_bytes, 'TTF_COUR_REG mismatch'
    assert fp_map[pe.TTF_BOLD] == bold_bytes, 'TTF_BOLD mismatch'
    assert fp_map[pe.TTF_COUR_BOLD] == bold_bytes, 'TTF_COUR_BOLD mismatch'

    cfg_code_cnt = 0
    for fp, idx, off, size, u1, attr, u2 in s.toc_rows:
        if size:
            d = blob[off:off + size]
            if d[:11] == b'[ClassInfo]' and b'TTTextureFont' in d and any(t in d for t in pe.FONT_TARGETS):
                if b'[Code]' in d:
                    m_cs = re.search(rb'\[CharSize\]\r?\n([\s\S]*?)(?=\r?\n\[)', d)
                    assert m_cs, f'Missing [CharSize] section in font cfg fp={fp}'
                    sizes = [int(x) for x in re.findall(rb'^[ \t]*\d+[ \t]+(\d+)', m_cs.group(1), flags=re.MULTILINE)]
                    assert sizes and max(sizes) <= pe.MAX_CHAR_SIZE, (
                        f'Font cfg fp={fp} exceeds MAX_CHAR_SIZE={pe.MAX_CHAR_SIZE}: {sizes}'
                    )
                    cfg_code_cnt += 1
    assert cfg_code_cnt == 11, f'Expected 11 patched font configs, got {cfg_code_cnt}'

    # Check newly added SFS text entries
    gw_dec = decode_prop_value(fp_map[pe.GWINDOW_FP].decode('ascii'))
    assert '确定' in gw_dec and '按 ESC 键返回游戏' in gw_dec, 'GWINDOW_FP not patched'
    un_dec = decode_prop_value(fp_map[pe.UNIT_NAMES_FP].decode('ascii'))
    assert '轻型坦克' in un_dec and '火炮' in un_dec, 'UNIT_NAMES_FP not patched'

    # Check loose sample & Cyrillic/truncation check
    for rel in (
        'i18n/hud_msg.properties',
        'Missions/Campaign/RU/ColdWinter/26ColdWinter.properties',
        'Missions/Campaign/RU/IL-2/Crimea1_1.properties',
        'Missions/412_Demo_Missions/AITaxiing.properties',
        'DGen/JA(H).properties',
        'DGen/campaignsRuL.dat',
        'DGen/campaignsDeC.dat',
        'Training/all.properties',
        'Training/Air_Combat.msg',
    ):
        p = os.path.join(game_dir, rel.replace('/', os.sep))
        raw = open(p, 'rb').read()
        raw.decode('ascii')
        dec = decode_prop_value(raw.decode('ascii'))
        assert not re.search(r'[\u0400-\u04FF]', dec), f'Cyrillic found in {rel}'
        assert re.search(r'[\u4e00-\u9fff]', dec), f'Missing CJK in {rel}'
        if rel == 'DGen/JA(H).properties':
            assert '{FULLRANK}' in dec and '{LASTNAME}' in dec, f'Missing DGen placeholder in {rel}'
        elif rel == 'DGen/campaignsRuL.dat':
            assert dec.startswith('* ') and '\nLeningrad41 ' in dec, f'Invalid {rel}'
        elif rel == 'DGen/campaignsDeC.dat':
            assert dec.startswith('* ') and '\nLvov41 ' in dec, f'Invalid {rel}'

    print(
        f'VERIFY OK: SFS={s.toc_count} entries, size={os.path.getsize(sfs_p):,} B, '
        f'font_cfgs={cfg_code_cnt}, 4 TTFs=NotoSansSC subsets.'
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description='IL-2 Sturmovik 1946 汉化补丁工具')
    parser.add_argument('command', nargs='?', choices=('install', 'uninstall', 'verify'), help='执行动作')
    parser.add_argument('--game-dir', default='', help='游戏根目录路径')
    parser.add_argument('--payload', default=None, help='可选：指定 payload.zip 或工程目录')
    parser.add_argument('--keep-backup', action='store_true', help='卸载时保留 zh_backup')
    parser.add_argument('--no-proc-check', action='store_true', help='跳过 il2fb.exe 进程检测（测试用）')
    parser.add_argument('--verify-payload', action='store_true', help='仅校验证内嵌/外部纯译文负载合规性')
    args = parser.parse_args(argv)

    store = pe.PayloadStore(args.payload)
    try:
        if args.verify_payload:
            return verify_payload(store)
        if not args.command:
            parser.print_help()
            return 2
        if not args.game_dir:
            found = pe.detect_game_dirs()
            if not found:
                print('ERROR: 未提供 --game-dir 且未自动检测到游戏目录。')
                return 1
            args.game_dir = found[0]

        if args.command == 'install':
            pe.install_patch(
                args.game_dir,
                store,
                log_cb=print,
                check_running=not args.no_proc_check,
            )
            return 0
        if args.command == 'uninstall':
            pe.uninstall_patch(
                args.game_dir,
                log_cb=print,
                remove_backup=not args.keep_backup,
                check_running=not args.no_proc_check,
            )
            return 0
        if args.command == 'verify':
            return verify_installed(args.game_dir, store)
    finally:
        store.close()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
