# -*- coding: utf-8 -*-
"""Automated QA checker for all clean translation JSONs under 06_补丁工程/data/."""
import argparse
import json
import os
import re
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ENG_DIR = os.path.dirname(SCRIPT_DIR)
RAW_AC_PATH = os.environ.get('IL2_RAW_AC_PATH', '')
CAMP_SRC_PATH = os.environ.get('IL2_CAMP_SRC_PATH', '')

sys.path.insert(0, os.path.join(ENG_DIR, 'src'))
from prop_codec import encode_prop_value

CJK_RE = re.compile(r'[\u4e00-\u9fff]')
CYR_RE = re.compile(r'[\u0400-\u04FF]+')
DOUBLE_ESC_RE = re.compile(r'\\u[0-9A-Fa-f]{4}|\\n')
HW_PUNCT_RE = re.compile(r'[\u4e00-\u9fff][(),:;?!]|[(),:;?!][\u4e00-\u9fff]')
COMMON_EN_RE = re.compile(
    r'\b(the|and|with|that|this|from|have|will|your|their|they|were|been|which|about|'
    r'literally|priorities|Droptanks|Clutch|engaged|disengaged|Full|rich|ENABLED)\b'
)


def iter_all_entries():
    sfs_dir = os.path.join(ENG_DIR, 'data', 'sfs')
    for fn in sorted(os.listdir(sfs_dir)):
        if not fn.endswith('.json'):
            continue
        obj = json.load(open(os.path.join(sfs_dir, fn), encoding='utf-8'))
        if fn == 'map.json':
            for k, v in obj.get('entries', {}).items():
                yield f'sfs/map.json:entries/{k}', v
            for k, v in obj.get('append_if_missing', {}).items():
                yield f'sfs/map.json:append/{k}', v
        else:
            for k, v in obj.items():
                yield f'sfs/{fn}:{k}', v

    loose_dir = os.path.join(ENG_DIR, 'data', 'loose')
    for fn in sorted(os.listdir(loose_dir)):
        if not fn.endswith('.json'):
            continue
        obj = json.load(open(os.path.join(loose_dir, fn), encoding='utf-8'))
        if fn in ('hud_msg.json', 'training_list.json'):
            for k, v in obj.items():
                yield f'loose/{fn}:{k}', v
        elif fn == 'dgen_campaigns.json':
            for cname, entry in obj.items():
                yield f'loose/{fn}:{cname}#title', entry['title']
                yield f'loose/{fn}:{cname}#description', entry['description']
                for tid, tval in entry.get('theaters', {}).items():
                    yield f'loose/{fn}:{cname}#{tid}', tval
        else:
            for rel, fields in obj.items():
                for fk, fv in fields.items():
                    yield f'loose/{fn}:{rel}#{fk}', fv


def run_qa(strict: bool = False) -> int:
    non_bmp = []
    double_esc = []
    cyr_hits = []
    corner_quotes = []
    straight_quotes = []
    unbalanced_quotes = []
    double_dash = []
    hw_punct = []
    en_leaks = []
    untranslated_mission = []
    trad_hits = []
    empty_sections = []
    single_quotes = []
    codepoints = set()

    TRAD_BAD = set('裝馬搶責幾線來過')

    all_texts = []
    for loc, val in iter_all_entries():
        all_texts.append(val)
        for ch in val:
            if ord(ch) >= 128:
                codepoints.add(ord(ch))
        try:
            encode_prop_value(val)
        except Exception as e:
            non_bmp.append((loc, str(e)))
        if DOUBLE_ESC_RE.search(val):
            double_esc.append((loc, DOUBLE_ESC_RE.findall(val)[:3]))
        if CYR_RE.search(val):
            cyr_hits.append((loc, CYR_RE.findall(val)))
        if '「' in val or '」' in val:
            corner_quotes.append(loc)
        if '"' in val and not loc.startswith('sfs/loadout.json'):
            straight_quotes.append(loc)
        if val.count('“') != val.count('”') or val.count('‘') != val.count('’'):
            unbalanced_quotes.append((loc, val.count('“'), val.count('”'), val.count('‘'), val.count('’')))
        if '--' in val and not loc.startswith('sfs/ctrl.json'):
            double_dash.append(loc)
        if HW_PUNCT_RE.search(val) and not re.search(r'\(&[A-Z]\)$', val):
            hw_punct.append((loc, HW_PUNCT_RE.findall(val)[:4]))
        tb = sorted({c for c in val if c in TRAD_BAD})
        if tb:
            trad_hits.append((loc, ''.join(tb)))
        if loc.startswith(('loose/campaign.json', 'loose/single.json')) and loc.endswith('#Description'):
            if re.search(r'(?:^|\n)(?:目标|说明|简报|你的目标|任务)：[ \t]*\n\s*\n\s*(?:玩家机型：|战斗机掩护：|目标：|$)', val):
                empty_sections.append(loc)
        if loc.startswith('loose/dgen_endings.json:') and ('{FULLRANK}' not in val or '{LASTNAME}' not in val):
            raise RuntimeError(f'Missing {{FULLRANK}}/{{LASTNAME}} placeholder in {loc}')
        if re.search(r"[\u4e00-\u9fff：，。！？\n]'[^'\n]{1,30}'", val):
            single_quotes.append(loc)

        if CJK_RE.search(val):
            hits = COMMON_EN_RE.findall(val)
            if hits:
                en_leaks.append((loc, hits[:5]))
        elif loc.startswith(('loose/single.json', 'loose/campaign.json', 'loose/demo.json')):
            if re.search(r'[A-Za-z]{3,}', val):
                untranslated_mission.append((loc, val[:60]))

    full_txt = '\n'.join(all_texts)
    drift = {
        'Bf 109 (space)': len(re.findall(r'Bf 109', full_txt)),
        'Bf-109 (hyphen)': len(re.findall(r'Bf-109', full_txt)),
        'Fw 190 (space)': len(re.findall(r'Fw 190', full_txt)),
        'Fw-190/FW-190 (hyphen)': len(re.findall(r'F[wW]-190', full_txt)),
        'Ju 87 (space)': len(re.findall(r'Ju 87', full_txt)),
        'Ju-87 (hyphen)': len(re.findall(r'Ju-87', full_txt)),
        '零式 vs 零战': (len(re.findall(r'零式', full_txt)), len(re.findall(r'零战', full_txt))),
        '伊尔-2 vs IL-2/Il-2': (len(re.findall(r'伊尔-?2', full_txt)), len(re.findall(r'(?:IL|Il)-2', full_txt))),
        '拉格-3 vs LaGG-3': (len(re.findall(r'拉格-?3', full_txt)), len(re.findall(r'LaGG-?3', full_txt))),
        '米格-3 vs MiG-3': (len(re.findall(r'米格-?3', full_txt)), len(re.findall(r'MiG-?3', full_txt))),
        '雅克- vs Yak-': (len(re.findall(r'雅克-?\d', full_txt)), len(re.findall(r'Yak-?\d', full_txt))),
        '佩-2 vs Pe-2': (len(re.findall(r'佩-?2', full_txt)), len(re.findall(r'Pe-?2', full_txt))),
        '毫米 vs mm': (len(re.findall(r'毫米', full_txt)), len(re.findall(r'\d+\s*mm\b', full_txt))),
        '公里/小时 vs km/h': (len(re.findall(r'公里/小时', full_txt)), len(re.findall(r'km/h', full_txt))),
        '「」 vs “”': (len(re.findall(r'[「」]', full_txt)), len(re.findall(r'[“”]', full_txt))),
    }

    print('=== QA REPORT ===')
    print(f'Unique non-ASCII codepoints : {len(codepoints)}')
    print(f'P0 Non-BMP / encode errors  : {len(non_bmp)}', non_bmp[:5])
    print(f'P0 Double escapes (\\u / \\n) : {len(double_esc)}', double_esc[:5])
    print(f'P0 Cyrillic chars           : {len(cyr_hits)}', cyr_hits[:10])
    print(f'P1 Corner quotes (「」)     : {len(corner_quotes)}')
    print(f'P1 Straight quotes (")      : {len(straight_quotes)}', straight_quotes[:5])
    print(f'P1 Unbalanced curly quotes  : {len(unbalanced_quotes)}', unbalanced_quotes[:5])
    print(f'P1 Double hyphen (--)       : {len(double_dash)}')
    print(f'P1 Halfwidth punct near CJK : {len(hw_punct)}', hw_punct[:8])
    print(f'P1 Stray Traditional CJK    : {len(trad_hits)}', trad_hits[:8])
    print(f'P1 Empty mission sections   : {len(empty_sections)}', empty_sections[:8])
    print(f'P1 ASCII single quotes      : {len(single_quotes)}', single_quotes[:8])
    print(f'P1 English leak in CJK      : {len(en_leaks)}', en_leaks[:12])
    print(f'P1 Untranslated mission fld : {len(untranslated_mission)}', untranslated_mission[:10])
    print('Terminology / Style counts  :')
    for k, v in drift.items():
        print(f'  {k:24s}: {v}')

    # Ratio check against English originals (when optional reference paths are provided via env)
    low_ratios = []
    ac_zh = json.load(open(os.path.join(ENG_DIR, 'data', 'sfs', 'aircraft.json'), encoding='utf-8'))
    if RAW_AC_PATH and os.path.exists(RAW_AC_PATH):
        for line in open(RAW_AC_PATH, 'rb').read().decode('latin-1').split('\r\n'):
            m = re.match(r'^(\S+)[ \t]+(.*)$', line)
            if m and len(m.group(2)) > 200:
                k, en = m.group(1), m.group(2)
                zh = ac_zh.get(k, '')
                r = len(zh) / len(en)
                if r < 0.22:
                    low_ratios.append((f'ac:{k}', round(r, 3), len(en), len(zh)))

    camp_zh = json.load(open(os.path.join(ENG_DIR, 'data', 'loose', 'campaign.json'), encoding='utf-8'))
    if CAMP_SRC_PATH and os.path.exists(CAMP_SRC_PATH):
        camp_src = json.load(open(CAMP_SRC_PATH, encoding='utf-8'))
        for rel, fields in camp_src.items():
            if rel.endswith('_cs.properties') or rel not in camp_zh:
                continue
            en = fields.get('Description', '')
            if len(en) > 200 and '* * *' not in en and '***' not in en:
                zh = camp_zh[rel].get('Description', '')
                r = len(zh) / len(en)
                if r < 0.22:
                    low_ratios.append((f'camp:{rel}', round(r, 3), len(en), len(zh)))

    print(f'Low-ratio (<0.22) warnings  : {len(low_ratios)}', low_ratios[:10])

    if strict and (non_bmp or double_esc or cyr_hits or corner_quotes or straight_quotes or unbalanced_quotes or double_dash or hw_punct or trad_hits or empty_sections or single_quotes or en_leaks or untranslated_mission):
        return 1
    return 0


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--strict', action='store_true')
    args = parser.parse_args()
    raise SystemExit(run_qa(strict=args.strict))
