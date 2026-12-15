# -*- coding: utf-8 -*-
"""Deterministic formatting, quote, unit, and aircraft-hyphen normalizer for data/."""
import json
import os
import re

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ENG_DIR = os.path.dirname(SCRIPT_DIR)

GERMAN_PREFIXES = (
    'Bf', 'Fw', 'FW', 'Ju', 'He', 'Me', 'Ar', 'Ta', 'Hs', 'Fi', 'Go', 'Do', 'Bv', 'BV'
)
SPACE_MODEL_RE = re.compile(r'\b(' + '|'.join(GERMAN_PREFIXES) + r')\s+(\d{2,3})(?![0-9])')
FW_UPPER_RE = re.compile(r'\bFW-(\d{2,3})\b')
BMP_RE = re.compile(r'[A-Za-z0-9_.\-]+\.bmp\b', re.I)


def _straight_to_curly_quotes(s: str) -> str:
    """Convert even-paired ASCII straight quotes to Chinese curly quotes “...”."""
    if '"' not in s or s.count('"') % 2 != 0:
        return s
    out = []
    open_q = True
    for ch in s:
        if ch == '"':
            out.append('“' if open_q else '”')
            open_q = not open_q
        else:
            out.append(ch)
    return ''.join(out)


def normalize_value(val: str, is_ctrl: bool = False, is_loadout: bool = False) -> str:
    # 1. Protect .bmp skin filenames
    bmps = []

    def _hide_bmp(m):
        bmps.append(m.group(0))
        return f'__BMP_{len(bmps) - 1}__'

    s = BMP_RE.sub(_hide_bmp, val)

    # 2. Corner quotes -> curly quotes; straight quotes -> curly quotes (skip loadout inch marks)
    s = s.replace('「', '“').replace('」', '”')
    if not is_loadout:
        s = _straight_to_curly_quotes(s)

    # 3. Double/triple hyphens -> em-dash (outside ctrl.json)
    if not is_ctrl:
        s = s.replace('---', '——').replace('--', '——')

    # 4. Aircraft model hyphenation & casing (Bf 109 -> Bf-109, FW 190 / FW-190 -> Fw-190)
    def _hyphen_model(m):
        pref, num = m.group(1), m.group(2)
        if pref == 'FW':
            pref = 'Fw'
        elif pref == 'BV':
            pref = 'Bv'
        return f'{pref}-{num}'

    s = SPACE_MODEL_RE.sub(_hyphen_model, s)
    s = FW_UPPER_RE.sub(r'Fw-\1', s)

    # 5. Halfwidth parentheses containing CJK (skip (&O) / (&C) accelerators)
    s = re.sub(r'\s*\((?=[^)]*[\u4e00-\u9fff])([^)]*)\)', r'（\1）', s)

    # 6. Units & terminology drift
    s = s.replace('[km/h]', '[公里/小时]')
    s = re.sub(r'(\d+(?:\.\d+)?)\s*mm\b', r'\1毫米', s)
    s = s.replace('零战', '零式')
    s = s.replace('拉格-5', '拉-5').replace('拉格-7', '拉-7')

    # Restore protected .bmp filenames
    for idx, b in enumerate(bmps):
        s = s.replace(f'__BMP_{idx}__', b)
    return s


def process_all() -> None:
    changed = 0
    sfs_dir = os.path.join(ENG_DIR, 'data', 'sfs')
    for fn in sorted(os.listdir(sfs_dir)):
        if not fn.endswith('.json'):
            continue
        p = os.path.join(sfs_dir, fn)
        obj = json.load(open(p, encoding='utf-8'))
        is_ctrl = (fn == 'ctrl.json')
        is_loadout = (fn == 'loadout.json')
        if fn == 'map.json':
            for sec in ('entries', 'append_if_missing'):
                for k, v in list(obj[sec].items()):
                    nv = normalize_value(v, is_ctrl=False)
                    if nv != v:
                        obj[sec][k] = nv
                        changed += 1
        else:
            for k, v in list(obj.items()):
                nv = normalize_value(v, is_ctrl=is_ctrl, is_loadout=is_loadout)
                if nv != v:
                    obj[k] = nv
                    changed += 1
        with open(p, 'w', encoding='utf-8', newline='\n') as f:
            json.dump(obj, f, ensure_ascii=False, indent=2)
            f.write('\n')

    loose_dir = os.path.join(ENG_DIR, 'data', 'loose')
    for fn in sorted(os.listdir(loose_dir)):
        if not fn.endswith('.json'):
            continue
        p = os.path.join(loose_dir, fn)
        obj = json.load(open(p, encoding='utf-8'))
        if fn == 'hud_msg.json':
            for k, v in list(obj.items()):
                nv = normalize_value(v)
                if nv != v:
                    obj[k] = nv
                    changed += 1
        else:
            for rel, fields in obj.items():
                for fk, fv in list(fields.items()):
                    nv = normalize_value(fv)
                    if nv != fv:
                        fields[fk] = nv
                        changed += 1
        with open(p, 'w', encoding='utf-8', newline='\n') as f:
            json.dump(obj, f, ensure_ascii=False, indent=2)
            f.write('\n')

    print(f'normalize_text.py updated {changed} entries.')


if __name__ == '__main__':
    process_all()
